from __future__ import annotations

import json
import logging
from typing import Annotated, Optional, TypedDict

from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages

from backend.services.interview_service import generate_interview_questions
from backend.services.rag_pipeline import (
    analyze_intent,
    generate_answer,
    get_llm,
    rerank_results,
    retrieve_context,
    rewrite_query,
    verify_answer,
)
from backend.services.screening_service import screen_resume_against_jd
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

logger = logging.getLogger(__name__)


class AgentState(TypedDict):
    query: str
    user_id: Optional[int]
    chat_history: list[dict]
    intent: dict
    rewritten_query: str
    context_chunks: list[dict]
    reranked_chunks: list[dict]
    answer: str
    sources: list[dict]
    verification: dict
    route: str
    metadata: dict


def intent_classifier(state: AgentState) -> AgentState:
    """Classify the user query intent."""
    try:
        intent = analyze_intent(state["query"])
        state["intent"] = intent

        # Determine route based on intent
        intent_type = intent.get("intent", "general_qa")
        route_map = {
            "conversational": "direct",
            "general_qa": "rag",
            "resume_analysis": "rag",
            "interview_prep": "rag",
            "offer_details": "rag",
            "jd_analysis": "rag",
            "comparison": "rag",
            "unknown": "rag",
        }
        state["route"] = route_map.get(intent_type, "rag")
    except Exception as e:
        logger.warning(f"Intent classification failed: {str(e)}. Using default.")
        state["intent"] = {"intent": "general_qa", "entities": [], "sub_queries": [state["query"]], "complexity": "simple"}
        state["route"] = "rag"
    
    return state


def query_rewriter(state: AgentState) -> AgentState:
    """Rewrite the query for better retrieval."""
    try:
        rewritten = rewrite_query(state["query"], state.get("chat_history"))
        state["rewritten_query"] = rewritten
    except Exception as e:
        logger.warning(f"Query rewriting failed: {str(e)}. Using original query.")
        state["rewritten_query"] = state["query"]
    
    return state


def direct_generator(state: AgentState) -> AgentState:
    """Handle conversational queries directly without document retrieval."""
    try:
        llm = get_llm(temperature=0.4)
        chat_history = state.get("chat_history", [])
        history_text = ""
        if chat_history:
            recent = chat_history[-4:]
            history_text = "\n".join([f"{m['role'].title()}: {m['content']}" for m in recent])

        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are HR.ai, a friendly and intelligent HR assistant. Respond naturally and warmly to the user.
You can help with HR documents, resumes, job descriptions, policies, and general questions.
Keep responses concise and helpful."""),
            ("human", "Previous conversation:\n{history}\n\nUser: {query}")
        ])
        chain = prompt | llm | StrOutputParser()
        state["answer"] = chain.invoke({"query": state["query"], "history": history_text or "None"})
        state["sources"] = []
    except Exception as e:
        logger.warning(f"Direct generation failed: {str(e)}")
        state["answer"] = "Hello! How can I help you today?"
        state["sources"] = []
    return state


def retriever(state: AgentState) -> AgentState:
    """Retrieve relevant context chunks using both original and rewritten queries."""
    try:
        user_id = state.get("user_id")
        original_query = state["query"]
        rewritten_query = state["rewritten_query"]

        # Primary retrieval with rewritten query
        chunks = retrieve_context(rewritten_query, user_id=user_id, k=10)

        # Secondary retrieval with original query to preserve named entities (person names etc.)
        if original_query.strip().lower() != rewritten_query.strip().lower():
            original_chunks = retrieve_context(original_query, user_id=user_id, k=8)
            # Merge, deduplicating by content fingerprint
            seen = {c["content"][:120] for c in chunks}
            for c in original_chunks:
                if c["content"][:120] not in seen:
                    seen.add(c["content"][:120])
                    chunks.append(c)

        state["context_chunks"] = chunks
    except Exception as e:
        logger.warning(f"Context retrieval failed: {str(e)}. Continuing with empty context.")
        state["context_chunks"] = []

    return state


def reranker(state: AgentState) -> AgentState:
    """Rerank retrieved chunks."""
    try:
        if state["context_chunks"]:
            reranked = rerank_results(state["rewritten_query"], state["context_chunks"])
            state["reranked_chunks"] = reranked[:8]
        else:
            state["reranked_chunks"] = []
    except Exception as e:
        logger.warning(f"Reranking failed: {str(e)}. Using original order.")
        state["reranked_chunks"] = state["context_chunks"][:6] if state["context_chunks"] else []
    
    return state


def generator(state: AgentState) -> AgentState:
    """Generate answer from context."""
    try:
        if not state["reranked_chunks"]:
            state["answer"] = (
                "I don't have any documents to answer that question. "
                "Could you upload some relevant documents or try asking something else?"
            )
            state["sources"] = []
            return state

        system_context = ""
        intent_type = state["intent"].get("intent", "")
        if intent_type == "interview_prep":
            system_context = "Focus on providing actionable interview preparation advice based on the documents."
        elif intent_type == "offer_details":
            system_context = "Focus on extracting and presenting offer/compensation details clearly."
        elif intent_type == "resume_analysis":
            system_context = "Provide detailed analysis of the resume content."

        result = generate_answer(
            state["query"],
            state["reranked_chunks"],
            state.get("chat_history"),
            system_context,
        )
        state["answer"] = result["answer"]
        state["sources"] = result["sources"]
    except Exception as e:
        logger.error(f"Answer generation failed: {str(e)}")
        state["answer"] = (
            "I encountered an issue generating an answer. This might be a temporary service issue. "
            "Please try again in a moment."
        )
        state["sources"] = []
    
    return state


def critic(state: AgentState) -> AgentState:
    """Verify the generated answer."""
    try:
        if state["reranked_chunks"] and state["answer"]:
            verification = verify_answer(state["query"], state["answer"], state["reranked_chunks"])
            state["verification"] = verification
        else:
            state["verification"] = {"is_grounded": True, "confidence": 1.0}
    except Exception as e:
        logger.warning(f"Answer verification failed: {str(e)}. Skipping verification.")
        state["verification"] = {"is_grounded": True, "confidence": 0.5}
    return state


def should_continue(state: AgentState) -> str:
    """Determine if we need additional retrieval."""
    if not state.get("context_chunks"):
        return "end"
    return "rerank"


def build_agent_graph() -> StateGraph:
    """Build the LangGraph agent workflow."""
    workflow = StateGraph(AgentState)

    # Add nodes
    workflow.add_node("classify", intent_classifier)
    workflow.add_node("direct_generate", direct_generator)
    workflow.add_node("rewrite", query_rewriter)
    workflow.add_node("retrieve", retriever)
    workflow.add_node("rerank", reranker)
    workflow.add_node("generate", generator)
    workflow.add_node("critic", critic)

    # Entry point: classify intent, then branch
    workflow.set_entry_point("classify")
    workflow.add_conditional_edges(
        "classify",
        lambda state: state["route"],
        {"direct": "direct_generate", "rag": "rewrite"},
    )

    # Direct (conversational) path ends immediately
    workflow.add_edge("direct_generate", END)

    # RAG path
    workflow.add_edge("rewrite", "retrieve")
    workflow.add_conditional_edges(
        "retrieve",
        should_continue,
        {"rerank": "rerank", "end": "generate"},
    )
    workflow.add_edge("rerank", "generate")
    workflow.add_edge("generate", "critic")
    workflow.add_edge("critic", END)

    return workflow.compile()


# Singleton agent
_agent = None


def get_agent():
    global _agent
    if _agent is None:
        _agent = build_agent_graph()
    return _agent


def run_agent(
    query: str,
    user_id: Optional[int] = None,
    chat_history: list[dict] = None,
    metadata: dict = None,
) -> dict:
    """Run the agentic RAG pipeline with comprehensive error handling."""
    try:
        agent = get_agent()

        initial_state: AgentState = {
            "query": query,
            "user_id": user_id,
            "chat_history": chat_history or [],
            "intent": {},
            "rewritten_query": "",
            "context_chunks": [],
            "reranked_chunks": [],
            "answer": "",
            "sources": [],
            "verification": {},
            "route": "rag",
            "metadata": metadata or {},
        }

        try:
            result = agent.invoke(initial_state)
        except TimeoutError:
            logger.error("Agent execution timed out")
            return {
                "answer": "The query took too long to process. Please try a simpler query or try again later.",
                "sources": [],
                "intent": {"intent": "general_qa"},
                "verification": {},
            }
        except Exception as e:
            logger.error(f"Agent execution failed: {str(e)}", exc_info=True)
            return {
                "answer": "I encountered a service error while processing your query. Please try again.",
                "sources": [],
                "intent": {"intent": "general_qa"},
                "verification": {},
            }

        return {
            "answer": result["answer"] or "I was unable to generate an answer. Please try again.",
            "sources": result.get("sources", []),
            "intent": result.get("intent", {}),
            "verification": result.get("verification", {}),
        }
    
    except Exception as e:
        logger.error(f"Unexpected error in run_agent: {str(e)}", exc_info=True)
        return {
            "answer": "An unexpected error occurred. Please try again.",
            "sources": [],
            "intent": {"intent": "general_qa"},
            "verification": {},
        }

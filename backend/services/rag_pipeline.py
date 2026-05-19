from __future__ import annotations

import json
import logging
from typing import Optional

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq

from backend.config import settings
from backend.vector_store.chroma_store import similarity_search

logger = logging.getLogger(__name__)


def get_llm(temperature: float = 0.1) -> ChatGroq:
    return ChatGroq(
        api_key=settings.groq_api_key,
        model_name=settings.groq_model,
        temperature=temperature,
        max_tokens=4096,
    )


def analyze_intent(query: str) -> dict:
    """Classify query intent and extract key entities."""
    try:
        llm = get_llm(temperature=0)
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are an intent classifier for an HR assistant. Classify the user query into one of these categories:
- conversational: Greetings, small talk, thanks, casual chat (e.g. 'hi', 'hello', 'how are you', 'thanks')
- general_qa: General HR policy questions, benefits, leave, compliance
- resume_analysis: Questions about resume content, skills, experience
- interview_prep: Interview preparation, questions, tips
- offer_details: Offer letter details, compensation, joining
- jd_analysis: Job description analysis, requirements
- comparison: Comparing policies, candidates, documents
- unknown: Cannot determine intent

Also extract key entities (names, skills, departments, dates, etc.).

Respond in JSON format:
{{"intent": "category", "entities": ["entity1", "entity2"], "sub_queries": ["sub_query1"], "complexity": "simple|moderate|complex"}}"""),
            ("human", "{query}")
        ])
        chain = prompt | llm | StrOutputParser()
        result = chain.invoke({"query": query})
        try:
            # Extract JSON from the response
            if "```json" in result:
                result = result.split("```json")[1].split("```")[0]
            elif "```" in result:
                result = result.split("```")[1].split("```")[0]
            return json.loads(result.strip())
        except (json.JSONDecodeError, IndexError):
            return {"intent": "general_qa", "entities": [], "sub_queries": [query], "complexity": "simple"}
    except Exception as e:
        logger.warning(f"Intent analysis failed: {str(e)}")
        return {"intent": "general_qa", "entities": [], "sub_queries": [query], "complexity": "simple"}


def rewrite_query(query: str, chat_history: list[dict] = None) -> str:
    """Rewrite query for better retrieval, incorporating chat history context."""
    try:
        llm = get_llm(temperature=0)
        history_context = ""
        if chat_history:
            recent = chat_history[-4:]
            history_context = "\n".join([f"{m['role']}: {m['content']}" for m in recent])

        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are a query rewriter for an HR document retrieval system. 
Rewrite the user query to be more specific and better suited for semantic search.
If there is conversation history, resolve any pronouns or references.
Keep the rewritten query concise but comprehensive.
Return ONLY the rewritten query, nothing else."""),
            ("human", "Chat history:\n{history}\n\nUser query: {query}\n\nRewritten query:")
        ])
        chain = prompt | llm | StrOutputParser()
        return chain.invoke({"query": query, "history": history_context or "No prior conversation"})
    except Exception as e:
        logger.warning(f"Query rewriting failed: {str(e)}. Using original query.")
        return query


def retrieve_context(
    query: str,
    user_id: Optional[int] = None,
    document_type: Optional[str] = None,
    k: int = 12,
) -> list[dict]:
    """Retrieve relevant document chunks using hybrid search."""
    try:
        filter_dict = {}
        if user_id is not None:
            filter_dict["user_id"] = user_id
        if document_type:
            filter_dict["document_type"] = document_type

        results = similarity_search(query, k=k, filter_dict=filter_dict if filter_dict else None)
        return results if results else []
    except Exception as e:
        logger.warning(f"Context retrieval failed: {str(e)}. Returning empty context.")
        return []


def rerank_results(query: str, results: list[dict]) -> list[dict]:
    """Rerank results using LLM-based relevance scoring."""
    try:
        if len(results) <= 3:
            return results

        llm = get_llm(temperature=0)
        chunks_text = "\n---\n".join(
            [f"[Chunk {i}] (Source: {r['metadata'].get('filename', 'unknown')})\n{r['content'][:500]}"
             for i, r in enumerate(results)]
        )

        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are a relevance judge. Given a query and document chunks, rank them by relevance.
Return a JSON list of chunk indices ordered by relevance (most relevant first).
Only include indices of chunks that are actually relevant to the query.
Format: {{"ranked_indices": [2, 0, 5, 1]}}"""),
            ("human", "Query: {query}\n\nChunks:\n{chunks}")
        ])
        chain = prompt | llm | StrOutputParser()
        result = chain.invoke({"query": query, "chunks": chunks_text})

        try:
            if "```json" in result:
                result = result.split("```json")[1].split("```")[0]
            elif "```" in result:
                result = result.split("```")[1].split("```")[0]
            parsed = json.loads(result.strip())
            indices = parsed.get("ranked_indices", list(range(len(results))))
            return [results[i] for i in indices if i < len(results)]
        except (json.JSONDecodeError, IndexError, KeyError):
            logger.warning("Failed to parse reranking results. Returning original order.")
            return results
    except Exception as e:
        logger.warning(f"Reranking failed: {str(e)}. Returning original order.")
        return results


def generate_answer(
    query: str,
    context_chunks: list[dict],
    chat_history: list[dict] = None,
    system_context: str = "",
) -> dict:
    """Generate a grounded answer with citations."""
    try:
        llm = get_llm(temperature=0.2)

        # Build context string with source markers
        context_parts = []
        sources = []
        for i, chunk in enumerate(context_chunks):
            filename = chunk["metadata"].get("filename", "Unknown")
            context_parts.append(f"[Source {i+1}: {filename}]\n{chunk['content']}")
            sources.append({
                "index": i + 1,
                "filename": filename,
                "document_type": chunk["metadata"].get("document_type", "unknown"),
                "excerpt": chunk["content"][:200],
            })

        context_text = "\n\n---\n\n".join(context_parts)

        history_text = ""
        if chat_history:
            recent = chat_history[-6:]
            history_text = "\n".join([f"{m['role'].title()}: {m['content']}" for m in recent])

        system_prompt = f"""You are HR.ai, a smart and helpful HR assistant. You answer questions based on the uploaded documents.

TONE & STYLE:
- Be clear, friendly, and direct
- Be concise but complete — extract ALL relevant details from the documents
- Sound natural, like a knowledgeable colleague

STRICT RULES:
1. Answer from the provided document context. For document questions, ONLY use what is in the documents.
2. If the information is clearly present in the context, extract and present it fully — never say "I don't have information" when the answer is right there in the sources.
3. If the information is genuinely not in any provided document, say: "This information is not available in the uploaded documents."
4. Never fabricate details, dates, names, durations, or figures not explicitly found in the documents.
5. Never reference or speculate about sources that are NOT listed in the current context. Only cite sources you can actually see.
6. Cite sources using [Source X: filename] for specific facts.
7. When a question asks about a specific person, scan ALL provided sources thoroughly before responding.
{system_context}"""

        prompt = ChatPromptTemplate.from_messages([
            ("system", system_prompt),
            ("human", """Previous conversation:
{history}

Document Context:
{context}

User Question: {query}

Provide a comprehensive, well-cited answer:""")
        ])

        chain = prompt | llm | StrOutputParser()
        answer = chain.invoke({
            "query": query,
            "context": context_text,
            "history": history_text or "No prior conversation",
        })

        return {"answer": answer, "sources": sources}
    except Exception as e:
        logger.error(f"Answer generation failed: {str(e)}")
        return {
            "answer": "I encountered an error generating an answer. Please try rephrasing your question.",
            "sources": []
        }


def verify_answer(query: str, answer: str, context_chunks: list[dict]) -> dict:
    """Verify the answer is grounded in context (critic agent)."""
    try:
        llm = get_llm(temperature=0)
        context_text = "\n---\n".join([c["content"][:500] for c in context_chunks])

        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are a fact-checker for an HR assistant. Verify that the answer is fully grounded in the provided context.
Check for:
1. Hallucinations (claims not in context)
2. Misattributions (wrong source cited)
3. Missing important information from context
4. Accuracy of citations

Respond in JSON:
{{"is_grounded": true/false, "confidence": 0.0-1.0, "issues": ["issue1"], "suggestion": "optional improvement"}}"""),
            ("human", "Query: {query}\nAnswer: {answer}\nContext: {context}")
        ])
        chain = prompt | llm | StrOutputParser()
        result = chain.invoke({"query": query, "answer": answer, "context": context_text})

        try:
            if "```json" in result:
                result = result.split("```json")[1].split("```")[0]
            elif "```" in result:
                result = result.split("```")[1].split("```")[0]
            return json.loads(result.strip())
        except (json.JSONDecodeError, IndexError):
            logger.warning("Failed to parse verification result. Assuming grounded.")
            return {"is_grounded": True, "confidence": 0.7, "issues": [], "suggestion": ""}
    except Exception as e:
        logger.warning(f"Answer verification failed: {str(e)}. Assuming grounded.")
        return {"is_grounded": True, "confidence": 0.5, "issues": [], "suggestion": ""}


def run_rag_pipeline(
    query: str,
    user_id: Optional[int] = None,
    chat_history: list[dict] = None,
    document_type: Optional[str] = None,
    system_context: str = "",
) -> dict:
    """Execute the full RAG pipeline."""
    # Step 1: Intent analysis
    intent_info = analyze_intent(query)

    # Step 2: Query rewriting
    rewritten_query = rewrite_query(query, chat_history)

    # Step 3: Retrieve context
    context_chunks = retrieve_context(
        rewritten_query,
        user_id=user_id,
        document_type=document_type,
        k=12,
    )

    if not context_chunks:
        return {
            "answer": "I could not find any relevant information in the uploaded documents. Please make sure you have uploaded the relevant documents and try rephrasing your question.",
            "sources": [],
            "intent": intent_info,
        }

    # Step 4: Rerank
    reranked = rerank_results(rewritten_query, context_chunks)

    # Step 5: Generate answer
    result = generate_answer(query, reranked[:8], chat_history, system_context)

    # Step 6: Verify answer
    verification = verify_answer(query, result["answer"], reranked[:8])

    if not verification.get("is_grounded", True) and verification.get("confidence", 1.0) < 0.5:
        result["answer"] += "\n\n⚠️ *Note: This answer may not be fully supported by the available documents. Please verify the information.*"

    result["intent"] = intent_info
    result["verification"] = verification
    return result

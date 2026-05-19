# 🏢 HR.ai — Intelligent HR RAG Assistant

A production-grade, agentic HR assistant powered by RAG (Retrieval-Augmented Generation) and LangGraph. Upload company documents and interact naturally to get accurate answers, intelligent resume screening, and interview support.

## 🏗️ Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                        Streamlit Frontend                         │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌────────────────────┐ │
│  │  Login   │ │Documents │ │   Chat   │ │  Admin Panel       │ │
│  │ Register │ │ Upload   │ │Interface │ │  Screening/Interview│ │
│  └──────────┘ └──────────┘ └──────────┘ └────────────────────┘ │
└────────────────────────────────┬────────────────────────────────┘
                                 │ REST API
┌────────────────────────────────┼────────────────────────────────┐
│                     FastAPI Backend                               │
│  ┌─────────┐ ┌──────────┐ ┌──────────┐ ┌────────────────────┐  │
│  │  Auth   │ │Documents │ │  Chat    │ │  Admin/Screening   │  │
│  │ Router  │ │  Router  │ │  Router  │ │     Router         │  │
│  └─────────┘ └──────────┘ └──────────┘ └────────────────────┘  │
│                                                                   │
│  ┌───────────────────────────────────────────────────────────┐   │
│  │              LangGraph Agentic Workflow                     │   │
│  │  Intent → Rewrite → Retrieve → Rerank → Generate → Critic │   │
│  └───────────────────────────────────────────────────────────┘   │
│                                                                   │
│  ┌──────────────┐  ┌───────────────┐  ┌────────────────────┐    │
│  │  Ingestion   │  │ RAG Pipeline  │  │ Screening/Interview│    │
│  │   Service    │  │   Service     │  │     Services       │    │
│  └──────────────┘  └───────────────┘  └────────────────────┘    │
└────────────────────────────────┬────────────────────────────────┘
                                 │
         ┌───────────────────────┼───────────────────────┐
         │                       │                       │
   ┌─────┴─────┐         ┌──────┴──────┐        ┌──────┴──────┐
   │  ChromaDB  │         │   SQLite    │        │  Groq LLM   │
   │Vector Store│         │  Database   │        │ (Llama 3.3) │
   └───────────┘         └─────────────┘        └─────────────┘
```

## ✨ Features

### For Users
- **Document Upload**: Upload resumes, JDs, offer letters, policies (PDF/DOCX/TXT)
- **AI Chat**: Natural language Q&A with inline source citations
- **Interview Prep**: Get personalized interview preparation based on your documents
- **Multi-turn Memory**: Contextual conversations across sessions

### For Admins
- **Candidate Management**: View all registered candidates and their profiles
- **ATS Resume Screening**: Score resumes against JDs with detailed analysis (40-point scoring system)
- **Candidate Analysis**: Classify experience level (fresher/intermediate/experienced/senior)
- **Interview Generation**: Role-specific, difficulty-adjusted interview questions
- **Admin AI Chat**: Query candidate profiles, policies, and HR data with AI assistance
- **Shortlisting Insights**: Clear reasons for acceptance/rejection with automated categorization

### RAG Pipeline
- Intent classification & query decomposition
- Semantic chunking with metadata enrichment
- Hybrid retrieval with relevance scoring
- LLM-based reranking
- Grounded generation with source citations
- Self-verification (critic agent) to catch hallucinations

## 📋 Resume Screening & Candidate Analysis

### ATS Scoring System (0-100)

The intelligent screening system uses a **weighted scoring model** to evaluate candidates:

| Criteria | Weight | Evaluation |
|----------|--------|-----------|
| **Skills Match** | 40% | How well candidate skills align with JD requirements |
| **Experience Relevance** | 25% | Quality and duration of relevant work experience |
| **Education Fit** | 15% | Educational background alignment with role |
| **Resume Presentation** | 10% | Document quality, clarity, structure, formatting |
| **Additional Qualifications** | 10% | Certifications, projects, awards, achievements |

### Experience Level Classification

The system automatically classifies candidates into experience tiers:

- **Fresher**: 0-1 years of professional experience
- **Intermediate**: 1-3 years of relevant experience
- **Experienced**: 3-7 years of strong, relevant experience
- **Senior**: 7+ years with leadership/mentoring background

### Recommendation Categories

Based on ATS scores, candidates are categorized for action:

| Category | Score | Action |
|----------|-------|--------|
| ✅ **Shortlisted** | 70+ | Strong match - proceed to interviews |
| ⏳ **Review** | 50-70 | Moderate match - manual review required |
| ❌ **Not Shortlisted** | <50 | Poor match - missing key criteria |

### Detailed Analysis Output

Each candidate analysis includes:
- **Core Competencies**: Primary skills and expertise areas
- **Technical Skills**: Programming languages, tools, frameworks
- **Soft Skills**: Communication, leadership, collaboration abilities
- **Strengths**: Top 3-5 standout qualities
- **Areas of Improvement**: Development opportunities
- **Career Trajectory**: Assessment of career growth and progression
- **Suitable Roles**: Recommended positions based on profile
- **Interview Focus Areas**: Key topics to explore in interviews

### Screening Efficiency Features

✓ **Automated Multi-Factor Scoring**: Eliminates manual calculation errors
✓ **Metadata Enrichment**: Experience years extracted from resume text
✓ **Skills Extraction**: AI identifies both explicit and implicit skills
✓ **Contextual Filtering**: Filters candidates by department, location, role type
✓ **Batch Processing**: Screen multiple candidates simultaneously
✓ **Comparative Analysis**: Side-by-side candidate comparison reports

## 🛠️ Tech Stack

| Component | Technology |
|-----------|-----------|
| Backend | FastAPI + Uvicorn |
| Frontend | Streamlit (multi-page) |
| LLM | Groq API (Llama 3.3 70B) |
| Embeddings | HuggingFace (sentence-transformers/all-MiniLM-L6-v2) |
| Vector DB | ChromaDB |
| Agentic Workflow | LangGraph |
| RAG Framework | LangChain |
| Database | SQLite + SQLAlchemy |
| Auth | JWT + bcrypt |
| Package Manager | uv |

## 🚀 Setup Instructions

### Prerequisites
- Python 3.11+
- [uv](https://docs.astral.sh/uv/) package manager

### Installation

```bash
# Clone the repository
git clone <repository-url>
cd RAG

# Install dependencies with uv
uv sync

# Or create venv and install
uv venv
source .venv/bin/activate  # macOS/Linux
uv pip install -e .
```

### Configuration

The `.env` file is pre-configured with API keys. Update if needed:

```env
GROQ_API_KEY=your-groq-api-key
HUGGINGFACE_API_KEY=your-hf-api-key
```

### Running the Application

**1. Start the Backend Server:**
```bash
cd RAG
uv run uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

**2. Start the Frontend (in a new terminal):**
```bash
cd RAG
uv run streamlit run frontend/Home.py --server.port 8501
```

**3. Access the application:**
- Frontend: http://localhost:8501
- API Docs: http://localhost:8000/docs

### Default Credentials
- **Admin**: admin@gmail.com / admin@123
- **Users**: Register through the UI

## 📁 Project Structure

```
RAG/
├── backend/
│   ├── main.py              # FastAPI app entry point
│   ├── config.py            # Configuration & settings
│   ├── database.py          # SQLAlchemy models & DB
│   ├── auth.py              # JWT authentication
│   ├── models.py            # Pydantic schemas
│   ├── routers/
│   │   ├── auth_router.py   # Auth endpoints
│   │   ├── documents.py     # Document upload/management
│   │   ├── chat.py          # Chat endpoint (/api/agent/chat)
│   │   └── admin.py         # Admin & screening endpoints
│   ├── services/
│   │   ├── ingestion.py     # Document ingestion & chunking
│   │   ├── rag_pipeline.py  # Full RAG pipeline
│   │   ├── screening_service.py  # ATS scoring
│   │   ├── interview_service.py  # Question generation
│   │   └── agents.py        # LangGraph workflow
│   └── vector_store/
│       └── chroma_store.py  # ChromaDB operations
├── frontend/
│   ├── Home.py              # Main page (Login/Register)
│   ├── pages/
│   │   ├── 2_Dashboard.py   # User dashboard
│   │   ├── 3_Documents.py   # Document management
│   │   ├── 4_Chat.py        # User AI chat interface
│   │   ├── 5_Admin_Panel.py # Admin candidate view
│   │   ├── 6_Resume_Screening.py  # ATS screening
│   │   ├── 7_Candidate_Analysis.py  # Deep analysis
│   │   ├── 8_Interview_Generator.py  # Question gen
│   │   └── 9_Admin_AI_Chat.py # Admin AI chat interface
│   └── utils/
│       ├── api_client.py    # Backend API client
│       └── state.py         # Session state management
├── sample_documents/        # Sample HR docs for testing
├── evaluation.py            # Evaluation script (15 test cases)
├── pyproject.toml           # UV project config
├── .env                     # Environment variables
└── README.md
```

## 📊 Evaluation

Run the evaluation script with the server running:

```bash
uv run python evaluation.py
```

This tests 15 diverse cases measuring:
- **Faithfulness**: Is the answer grounded in documents?
- **Answer Relevancy**: Is the response useful and on-topic?
- **Citation Accuracy**: Are sources properly cited?
- **Latency**: Response time within acceptable limits?

Results are saved to `evaluation_results.json`.

## 🔄 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/auth/register` | Register new user |
| POST | `/api/auth/login` | Login |
| GET | `/api/auth/me` | Get current user |
| POST | `/api/documents/upload` | Upload document |
| GET | `/api/documents/list` | List user documents |
| DELETE | `/api/documents/{id}` | Delete document |
| POST | `/api/agent/chat` | Chat with AI agent |
| GET | `/api/chat/sessions` | List chat sessions |
| GET | `/api/admin/candidates` | List all candidates (admin) |
| POST | `/api/admin/screen` | Screen resumes (admin) |
| POST | `/api/admin/analyze-candidate` | Analyze candidate (admin) |
| POST | `/api/admin/interview-questions` | Generate questions (admin) |

## 🔐 Admin AI Chat

The Admin AI Chat is a specialized interface for administrators to query and analyze system data using natural language:

### Capabilities

✅ **Candidate Profiling**: Query candidate skills, experience, and performance
✅ **HR Data Analysis**: Aggregate insights across multiple candidates
✅ **Policy Lookup**: Find and explain HR policies, benefits, leave rules
✅ **Comparative Analysis**: Compare candidates side-by-side
✅ **Hiring Recommendations**: Get AI suggestions on candidate suitability for roles
✅ **Skills Inventory**: Identify candidates with specific skill sets
✅ **Compliance Checks**: Verify policy compliance information

### Example Admin Queries

```
"Show me all candidates with 5+ years of backend experience"
"Which candidates have leadership experience?"
"Compare Rajesh Kumar and Anjali Singh for the PM role"
"What are our leave policy benefits for remote workers?"
"Summarize shortlisted candidates by technical skills"
"Generate a hiring recommendation report for Q3"
"Which roles require AWS certification?"
"What is our maternity leave duration?"
```

### Admin Chat Features

- **Persistent Sessions**: Save and resume conversations
- **Quick Queries**: One-click access to common reports
- **Source Citations**: See which documents support answers
- **Context Awareness**: Admin-mode access to all company data
- **Document Upload**: Analyze additional HR documents
- **Session History**: Track previous admin queries

### Admin vs User Chat

| Feature | User Chat | Admin Chat |
|---------|-----------|-----------|
| Access | Own documents only | All company data |
| Candidate Data | None | Full profiles |
| HR Policies | Public sections | Complete policies |
| Session Tracking | Personal | Organization-wide |
| Quick Queries | N/A | Available |
| Report Generation | Single doc | Aggregate data |

## 🧪 Sample Test Flow

1. Login as admin (admin@gmail.com / admin@123)
2. Register as a user with a resume
3. Upload sample documents (HR policy, JD, offer letter)
4. Chat: "What is the leave policy for new employees?"
5. Admin: Screen candidates against the JD
6. Admin: Analyze candidate experience level
7. Admin: Generate interview questions for selected round

## 📝 Notes

- First request after startup may be slower due to embedding model loading
- The system uses local sentence-transformers for embeddings (no API calls needed)
- Groq API provides fast inference (~1-3s for most queries)
- ChromaDB persists data locally in `./chroma_data/`


## Run Backend

cd d:\DAIVTECH_PROJECTS\RAG
.venv\Scripts\python.exe run_server.py


## Run Frontend

cd d:\DAIVTECH_PROJECTS\RAG
.venv\Scripts\python.exe run_frontend.py
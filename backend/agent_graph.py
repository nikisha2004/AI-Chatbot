from langgraph.graph import StateGraph, END
from typing import TypedDict, List
from langchain_core.messages import HumanMessage, AIMessage


# =========================
# STATE
# =========================

class AgentState(TypedDict):
    messages: List
    session_id: str


# =========================
# INTENT CLASSIFIER
# Smarter than keyword matching — priority ordered,
# checks specificity before falling through to LLM.
# =========================

def classify_intent(user_msg: str) -> str:
    """
    Returns one of:
      'document'   — user is asking about an uploaded file
      'calculator' — pure math expression
      'web'        — needs real-time / live data
      'llm'        — general knowledge, LLM can answer
    """
    msg = user_msg.lower().strip()

    # ── 1. DOCUMENT (most specific, check first) ──────────────────
    document_phrases = [
        "in the document", "in the file", "in the pdf",
        "from the document", "from the file", "uploaded",
        "summarize the document", "summarize the file",
        "what does the document", "what does the file",
        "according to the document", "based on the document",
        "document says", "file says",
        "the document mentions", "the file mentions",
        "the document states", "the file states",
        "the document describes", "the file describes",
        "the document explains", "the file explains",
    ]
    if any(phrase in msg for phrase in document_phrases):
        return "document"

    # ── 2. CALCULATOR (pure math — no words, just numbers+ops) ─────
    import re
    # matches expressions like "24*34", "100 + 50 / 2", "(3+4)*5"
    math_pattern = r"^[\d\s\.\+\-\*\/\(\)]+$"
    if re.match(math_pattern, user_msg.strip()):
        return "calculator"

    # ── 3. WEB / REAL-TIME (check BEFORE general LLM) ──────────────
    # These need live data — LLM alone can't answer accurately
    web_triggers = [
        # time-sensitive
        "today", "right now", "current", "currently", "live",
        "latest", "recent", "last week", "this week", "this month",
        "breaking", "just happened", "update",
        # stock / finance
        "stock", "price of", "share price", "market cap",
        "crypto", "bitcoin", "ethereum", "forex",
        # weather
        "weather", "temperature", "forecast", "humidity",
        # news
        "news", "headline","article", "reported", "according to the news"," what's happening",
        # sports
        "score", "match result", "who won", "standings", "injury report","upcoming games","sports news",
        # people / events that change
        "ceo of", "president of", "prime minister", "mayor of", "world leader", "election results", "nobel prize winner",
    ]
    if any(trigger in msg for trigger in web_triggers):
        return "web"

    # ── 4. DEFAULT → LLM ───────────────────────────────────────────
    return "llm"


# =========================
# AGENT NODE
# =========================

def agent_node(state: AgentState, llm, tools) -> AgentState:

    user_msg   = state["messages"][-1].content
    session_id = state["session_id"]

    intent = classify_intent(user_msg)

    # ── DOCUMENT ───────────────────────────────────────────────────
    if intent == "document":

        doc_context = tools["document"].invoke({
            "input": f"{session_id}::{user_msg}"
        })

        if doc_context and "not found" not in doc_context.lower():
            prompt = f"""You are answering strictly from an uploaded document.

DOCUMENT CONTEXT:
{doc_context}

USER QUESTION:
{user_msg}

Instructions:
- Answer only using the document content above.
- Do not add external knowledge.
- Format clearly with headings and bullet points where helpful.
- If the document doesn't contain the answer, say so clearly.
"""
        else:
            prompt = f"""The user asked about a document but no relevant content was found.

User Question: {user_msg}

Tell the user clearly that the information was not found in the uploaded document,
and suggest they try rephrasing or uploading the correct file.
"""

        response = llm.invoke(state["messages"] + [HumanMessage(content=prompt)])
        return {"messages": state["messages"] + [response]}

    # ── CALCULATOR ─────────────────────────────────────────────────
    if intent == "calculator":

        result = tools["calculator"].invoke({"expression": user_msg})
        return {
            "messages": state["messages"] + [AIMessage(content=str(result))]
        }

    # ── WEB SEARCH ─────────────────────────────────────────────────
    if intent == "web":

        search_results = tools["search"].invoke(user_msg)

        web_prompt = f"""You are answering using live web search results.

User Question:
{user_msg}

Search Results:
{search_results}

Instructions:
- Summarize the most relevant and recent information.
- Be concise and factual.
- Format with bullet points where helpful.
- Always include sources at the end in this format:
  Sources:
  - [Source Name](URL)
- If results are irrelevant or empty, say the information couldn't be found.
"""
        response = llm.invoke(state["messages"] + [HumanMessage(content=web_prompt)])
        return {"messages": state["messages"] + [response]}

    # ── DEFAULT: LLM WITH MEMORY ───────────────────────────────────
    prompt = f"""Use the full conversation history to give a helpful, accurate answer.

If the user has shared personal information earlier (like their name),
remember and use it naturally.

User Question:
{user_msg}

Be concise, clear, and well-formatted. Use bullet points or numbered
lists when explaining multi-step concepts.
"""
    response = llm.invoke(state["messages"] + [HumanMessage(content=prompt)])
    return {"messages": state["messages"] + [response]}


# =========================
# BUILD GRAPH
# =========================

def build_graph(llm, tools):

    graph = StateGraph(AgentState)

    graph.add_node(
        "agent",
        lambda s: agent_node(s, llm, tools)
    )

    graph.set_entry_point("agent")
    graph.add_edge("agent", END)

    return graph.compile()
import requests
from langchain.tools import tool
from rag.vector_store import search_documents
from ddgs import DDGS
from bs4 import BeautifulSoup


# =========================
# DOCUMENT SEARCH TOOL
# =========================

@tool
def document_search(input: str) -> str:
    """
    Search uploaded documents for relevant information.

    Input format:
        session_id::query

    Example:
        1234::What is AI?
    """
    try:
        if "::" not in input:
            return "Invalid format. Use session_id::query"

        session_id, query = input.split("::", 1)
        chunks = search_documents(session_id, query)

        if not chunks:
            return "No relevant results found in the uploaded document."

        return "\n\n".join(chunks)

    except Exception as e:
        print("DOCUMENT TOOL ERROR:", e)
        return "Error searching document."


# =========================
# CALCULATOR TOOL
# =========================

@tool
def calculator(expression: str) -> str:
    """
    Evaluate a safe mathematical expression.

    Example:
        24 * 34
        (100 + 50) / 3
    """
    try:
        # Only allow safe math characters
        allowed = set("0123456789+-*/.() ")
        if not all(c in allowed for c in expression):
            return "Invalid expression: only basic math operations allowed."

        result = eval(expression, {"__builtins__": {}})
        return f"Result: {result}"

    except Exception:
        return "Invalid mathematical expression."


# =========================
# WEB SEARCH TOOL 
# =========================

@tool
def web_search(query: str) -> str:
    """
    Search the web for real-time information: news, stock prices,
    weather, current events, sports scores, or anything requiring
    up-to-date data.

    Example:
        latest iPhone 16 price
        weather in Mumbai today
        AAPL stock price
    """
    try:
        results = []

        with DDGS() as ddgs:
            for r in ddgs.text(query, max_results=5):
                title   = r.get("title", "")
                body    = r.get("body", "")
                url     = r.get("href", "")
                results.append(
                    f"TITLE: {title}\nSNIPPET: {body}\nURL: {url}"
                )

        if not results:
            return "No search results found."

        return "\n\n".join(results)

    except Exception as e:
        print("WEB SEARCH ERROR:", e)
        return "Web search failed."


# =========================
# WEBPAGE READER (helper)
# =========================

def read_webpage(url: str) -> str:
    """Fetch and extract readable text from a webpage."""
    try:
        headers = {"User-Agent": "Mozilla/5.0"}
        response = requests.get(url, headers=headers, timeout=10)
        soup = BeautifulSoup(response.text, "html.parser")
        paragraphs = soup.find_all("p")
        text = " ".join([p.get_text() for p in paragraphs])
        return text[:4000]

    except Exception as e:
        print("WEBPAGE READ ERROR:", e)
        return "Could not read webpage."


# =========================
# RAW WEB SEARCH (returns structured results with URLs)
# =========================

def web_search_raw(query: str) -> str:
    """Raw web search — returns structured results with URLs."""
    return web_search.invoke(query)
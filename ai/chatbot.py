from langgraph.graph import StateGraph, START, END
from typing import TypedDict, Annotated
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage
from langchain_core.output_parsers import StrOutputParser
from langchain.schema.runnable import RunnableSequence
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph.message import add_messages
from langchain_pinecone import PineconeVectorStore
from langchain.chains import create_retrieval_chain
from langchain.chains.combine_documents import create_stuff_documents_chain
from langchain_core.prompts import ChatPromptTemplate
from langchain.chains import LLMChain
from flask import session
import datetime
from src.chat_helper import download_embeddings
from src.chat_prompt import system_prompt
from dotenv import load_dotenv
import sqlite3
import os

# ------------------------ Load Environment Variables ------------------------
load_dotenv()
PINECONE_API_KEY = os.getenv("PINECONE_API_KEY")
os.environ["PINECONE_API_KEY"] = PINECONE_API_KEY
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

# ------------------------ Setup Embeddings + Retriever ------------------------
embeddings = download_embeddings()
index_name = "candidate-chatbot"

docsearch = PineconeVectorStore.from_existing_index(
    index_name=index_name,
    embedding=embeddings
)
retriever = docsearch.as_retriever(search_type="mmr", search_kwargs={"k": 50, "lambda_mult": 0.5})

# ------------------------ Setup LLM (OpenAI) ------------------------
llm = ChatOpenAI(
    model="gpt-5-nano",
    api_key=OPENAI_API_KEY,
    temperature=1
)

# ------------------------ RAG Chain Setup ------------------------
rag_prompt = ChatPromptTemplate.from_messages([
    ("system", system_prompt),
    ("human", "{input}")
])
qa_chain = create_stuff_documents_chain(llm, rag_prompt)
rag_chain = create_retrieval_chain(retriever, qa_chain)

# ------------------------- Conditional Chain ------------------------
route_prompt = ChatPromptTemplate.from_messages([
    ("system",
    """
    You are a classifier. Read the user message ONLY and output one word:

    - Output "greeting" if the message is:
      * a greeting (hi, hello, hey, salam, etc.)
      * an exclamation (wow, nice!, amazing!, omg!, etc.)
      * a short emotional reaction

    - Output "rag" if answering the message requires retrieval or factual knowledge.

    - Output "hr" if the message requires HR intervention, e.g.:
      * "What is my application status?"
      * "When will shortlisted candidates be announced?"
      * "I want to know about results or interview schedules."

    Output ONLY one word: "greeting", "rag", or "hr".
    """),
    ("user", "{message}")
])


route_chain = route_prompt | llm | StrOutputParser()

# ------------------------ Question Rewriting Chain ------------------------
rewrite_prompt = ChatPromptTemplate.from_messages([
    ("system", "You are a helpful assistant that rewrites questions to be standalone."),
    ("user", "Given the chat history: {chat_history}, rewrite the question: {question} to be standalone.")
])
parser = StrOutputParser()
question_chain = RunnableSequence(rewrite_prompt, llm, parser)

# ------------------------ LangGraph Memory Setup ------------------------
class ChatState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    final_user_input: str

def router_node(state: ChatState):
    user_msg = state["messages"][-1].content
    route = route_chain.invoke({"message": user_msg}).strip().lower()
    print("Route detected:", route)
    if route not in ["greeting", "rag", "hr"]:
        route = "rag"  # fallback
    print(route)
    return {"route": route}

def greeting_node(state: ChatState):
    #print("greeting")
    user_msg = state["messages"][-1].content

    prompt = f"""
    The user said: "{user_msg}"
    You are an intelligent assistant for candidates applying for the job at the institute. 
    Your role is to respond warmly and formally to their greetings and not talk extra just be specific with greetings.
    """
    messages = [HumanMessage(content=prompt)]
    for chunk in llm.stream(messages):
        #print(chunk)
        if chunk.content:
            yield {"messages": [AIMessage(content=chunk.content)]}

def rewrite_question_node(state: ChatState):
    messages = state.get("messages", [])

    # Build conversation context
    conversation_context = ""
    for m in messages:
        role = "User" if isinstance(m, HumanMessage) else "Assistant"
        conversation_context += f"{role}: {m.content}\n"

    # Take the last user message
    current_query = next((m.content for m in reversed(messages) if isinstance(m, HumanMessage)), "")

    # Rewrite to standalone question (non-streamed)
    standalone_question = question_chain.invoke({
        "chat_history": conversation_context,
        "question": current_query
    })

    # Return as part of state for the next node
    return {"final_user_input": standalone_question}


def rag_node(state: ChatState):
    #print("rag")
    user_input = state.get("final_user_input", "")
    docs=retriever.invoke(user_input)
    context_str = "\n\n".join(d.page_content for d in docs)
    prompt_messages = rag_prompt.format_messages(
        input=user_input,
        context=context_str
    )
    # STREAM THE FINAL ANSWER
    for chunk in llm.stream(prompt_messages):
        if chunk.content:
            yield {"messages": [AIMessage(content=chunk.content)]}

def hr_consent_node(state: ChatState):
    user_msg = state["messages"][-1].content
    prompt = f"""
    "{user_msg}"
    """
    yield {"messages": [AIMessage(content=prompt)]}

# ------------------------ Database & Checkpointer ------------------------
conn = sqlite3.connect(database="chatbot.db", check_same_thread=False)
checkpointer = SqliteSaver(conn=conn)

graph = StateGraph(ChatState)
graph.add_node("router_node", router_node)
graph.add_node("greeting_node", greeting_node)
graph.add_node("rewrite_question_node",rewrite_question_node)
graph.add_node("rag_node", rag_node)
graph.add_node("hr_node", hr_consent_node)
graph.add_edge(START, "router_node")
graph.add_conditional_edges(
    "router_node",
    lambda state: state["route"],
    {
        "greeting": "greeting_node",
        "rag": "rewrite_question_node",
        "hr": "hr_node"
    }
)
graph.add_edge("greeting_node", END)
graph.add_edge("rewrite_question_node", "rag_node") 
graph.add_edge("rag_node", END)
graph.add_edge("hr_node", END)

chatbot = graph.compile(checkpointer=checkpointer)

# ------------------------ Retrieve All Threads ------------------------
def retrieve_all_threads():
    all_threads = set()
    for checkpoint in checkpointer.list(None):
        all_threads.add(checkpoint.config["configurable"]["thread_id"])
    return list(all_threads)

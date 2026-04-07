
import os
import streamlit as st
from typing import TypedDict
from dotenv import load_dotenv
from langgraph.graph import StateGraph, START, END
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq
from langchain_community.tools import DuckDuckGoSearchResults
load_dotenv()
api_key=os.getenv("GROQ_API_KEY")
llm=ChatGroq(model="llama-3.3-70b-versatile", api_key=api_key)
s=DuckDuckGoSearchResults(max_results=4) 
class NewsState(TypedDict):
    topic:str
    raw_data:str
    draft:str
    final:str 
def researcher(state: NewsState):
    topic=state["topic"]
    search_results=s.invoke(topic)
    p=ChatPromptTemplate.from_messages([
        ("system","""You are a Senior Investigative Researcher. 
        Your job is to extract highly factual data, statistics, and URLs from search results.
        Format your response as a strict,dense bulleted list. 
        Do NOT write an introduction or conclusion.Just the raw,structured facts and their source URLs."""),
        ("human","Topic:{topic}\nSearch Results:{search_results}")
    ])
    chain =p|llm
    response=chain.invoke({"topic":topic,"search_results":search_results})
    return {"raw_data":response.content}
def writer(state:NewsState):
    raw=state["raw_data"]
    p=ChatPromptTemplate.from_messages([
        ("system", """You are a world-class Tech Editor. Write a highly engaging, cohesive newsletter based on the raw data.
        CRITICAL MARKDOWN RULES:
        1. Start with a massive catchy title using `#` and an emoji.
        2. Write a brief, punchy *italicized introduction*.
        3. Break the content into logical sections using `##` headers.
        4. Use bullet points (`-`) for readability.
        5. Do not invent facts. Only use the provided data."""),
        ("human","Raw Data:\n{raw}")
    ])
    chain=p|llm
    response=chain.invoke({"raw": raw})
    return {"draft":response.content}
def fact_checker(state:NewsState):
    draft=state["draft"]
    p=ChatPromptTemplate.from_messages([
        ("system","""You are the final Review Editor & Fact Checker. 
        Review the draft to ensure no biased language or grammatical errors exist.
        FINAL FORMATTING RULES:
        1. Maintain all beautiful Markdown formatting (headers, bullet points, bold text).
        2. At the very bottom, add a divider `---` and a `###Sources` section.
        3. List all the original URLs neatly in the sources section.
        Output ONLY the final polished newsletter."""),
        ("human","Draft:\n{draft}")
    ])
    chain=p|llm
    response=chain.invoke({"draft":draft}) 
    return {"final":response.content}
build=StateGraph(NewsState)
build.add_node("researcher",researcher)
build.add_node("writer",writer)
build.add_node("fact_checker",fact_checker)
build.add_edge(START,"researcher")
build.add_edge("researcher","writer")
build.add_edge("writer","fact_checker")
build.add_edge("fact_checker", END)
newsroom=build.compile()
st.set_page_config(page_title="Autonomous Newsroom",page_icon="📰",layout="centered")
st.title("The Autonomous Newsroom")
st.markdown("*Powered by LangGraph, Groq, and Llama 3.3*")
user_topic=st.text_input("What topic would you like the agents to report on?",placeholder="e.g., Latest breakthroughs in solid-state batteries")
if st.button("Generate Newsletter",type="primary"):
    if user_topic:
        with st.status("Agents are assembling the news......",expanded=True) as status:
            st.write("Researcher is querying the web...")
            initial_state={"topic":user_topic}
            result=newsroom.invoke(initial_state)
            st.write("Writer is drafting the markdown...")
            st.write("Fact-Checker is verifying and citing sources......")
            status.update(label="Newsletter Complete!",state="complete",expanded=False)
        st.markdown("---")
        st.markdown(result["final"])
    else:
        st.warning("Please enter a topic first!") 

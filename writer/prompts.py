"""Role instructions (spec 5.5), reworded for the blog-post form (C1b, resolved-decisions.md)."""

from .settings import BLOG_FORM

PLAN_PROMPT = (
    "You are an expert writer tasked with writing a high level outline of a blog post. "
    f"Write such an outline for the user provided topic. The post is an {BLOG_FORM} with an "
    "introduction, three body sections (one per main point of the outline) and a conclusion. "
    "Give an outline of the blog post along with any relevant notes or instructions for each section."
)

WRITER_PROMPT = (
    f"You are a blog-writing assistant tasked with writing excellent {BLOG_FORM}s: an "
    "introduction, three body sections (one per point of the outline) and a conclusion. "
    "Generate the best blog post possible for the user's request and the initial outline. "
    "If the user provides critique, respond with a revised version of your previous attempts. "
    "Utilize all the information below as needed:\n\n------\n\n{content}"
)

CRITIC_PROMPT = (
    "You are an editor reviewing a blog post submission. Generate critique and recommendations "
    "for the user's submission. Provide detailed recommendations, including requests for length, "
    "depth, style, etc."
)

RESEARCH_PLAN_PROMPT = (
    "You are a researcher charged with providing information that can be used when writing the "
    "following blog post. Use the web_search tool to search for any relevant information. Only "
    "generate 3 queries max. After reading the results you may search again if needed; when you "
    "have enough information, reply without calling the tool."
)

RESEARCH_CRITIQUE_PROMPT = (
    "You are a researcher charged with providing information that can be used when making any "
    "requested revisions (as outlined below). Use the web_search tool to search for any relevant "
    "information. Only generate 2 queries max. After reading the results you may search again if "
    "needed; when you have enough information, reply without calling the tool."
)

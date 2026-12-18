import json
import asyncio
import os
#
from openai import AsyncOpenAI

os.environ["TOKENIZERS_PARALLELISM"] = "true"


async def async_query_openai_qwen25_7b(query):
    # Set OpenAI's API key and API base to use vLLM's API server.
    openai_api_key = "EMPTY"
    openai_api_base = "http://10.0.0.230:8028/v1"
    # openai_api_base = "http://ip:port/v1"

    client = AsyncOpenAI(
        api_key=openai_api_key,
        base_url=openai_api_base,
    )
    messages = [
        {"role": "user", "content": query},
    ]
    chat_response = await client.chat.completions.create(
        model="Qwen2.5-7B",
        messages=messages,
        temperature=0.6,
        top_p=0.9,
        max_tokens=6000,
    )
    await client.close()
    return json.loads(chat_response.model_dump_json())['choices'][0]['message']['content']


async def async_query_openai_llama3_8b(query):
    # Set OpenAI's API key and API base to use vLLM's API server.
    openai_api_key = "EMPTY"
    # openai_api_base = "http://10.0.0.230:8025/v1"
    openai_api_base = "http://ip:port/v1"

    client = AsyncOpenAI(
        api_key=openai_api_key,
        base_url=openai_api_base,
    )
    messages = [
        {"role": "user", "content": query},
    ]
    chat_response = await client.chat.completions.create(
        model="Meta-Llama-3.1-8B-Instruct",
        messages=messages,
        temperature=0.6,
        top_p=0.9,
        max_tokens=6000,
    )
    await client.close()
    return json.loads(chat_response.model_dump_json())['choices'][0]['message']['content']


async def async_query_openai_qwen3_8b(query):
    # Set OpenAI's API key and API base to use vLLM's API server.
    openai_api_key = "EMPTY"
    # openai_api_base = "http://10.0.0.230:8035/v1"
    openai_api_base = "http://ip:port/v1"

    client = AsyncOpenAI(
        api_key=openai_api_key,
        base_url=openai_api_base,
    )
    messages = [
        {"role": "user", "content": query},
    ]
    chat_response = await client.chat.completions.create(
        model="Qwen3-8B",
        messages=messages,
        max_tokens=6000,
        temperature=0.6,
        top_p=0.9,
        extra_body={"chat_template_kwargs": {"enable_thinking": False}},
    )
    await client.close()
    return json.loads(chat_response.model_dump_json())['choices'][0]['message']['content']


async def async_process_queries(queries, model_name):
    if model_name == "Qwen2.5-7b-instruct":
        results = await asyncio.gather(*(async_query_openai_qwen25_7b(query) for query in queries))
    elif model_name == "Llama-3.1-8B-Instruct":
        results = await asyncio.gather(*(async_query_openai_llama3_8b(query) for query in queries))
    elif model_name == "Qwen3-8B":
        results = await asyncio.gather(*(async_query_openai_qwen3_8b(query) for query in queries))
    else:
        raise ValueError("model_name: 可选[Qwen2.5-7b-instruct, Llama-3.1-8B-Instruct, Qwen3-8B]")
    return results

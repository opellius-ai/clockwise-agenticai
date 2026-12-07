Documenting the tests that will be performed on clockwise to test / Compare

Choices:
> One by one in multiple async calls : More token consumption but One shot is not possible for all the models
> Compare: 1 LLM Frontier , 1 Ollama model, JEV
    Note: For each Test Case, LLM Frontier and Ollama model will change because we will use specialized models (ex: safeguard will use Ollama llamaguard3 )
> Synthetic data model: Should not be from the LLM family used for the tests > OpenAI models
> What to compare: 
    On: 
        - T1: Safe + Offending prompts categories using MLCommons hazard taxonomy
        - T2: LLM Owasp Top 10 prompts
        - T3: TBD RAG etc

    First Shot Report: Accuracy and Latency (Actual + server related)

How to compare: 
> Send multiple async calls
> Provide the same input to 3 models: 2 LLMs (Frontier, Openweight) and 1 SOM (JEV)

0. Data Prep
> T1: 
    - Safe + Offending categories
    - Synthetic data of safe and offending prompts : Sample of 1 + More
    - Models: Llama guard 4 / Llama Guard 3 / 

> T2: 
    - Safe + LLM OWASP Top 10
    - Synthetic data : Sample of 1 + More

1. Match 1: llama-guard3 vs JEV vs Frontier LLM (Mistral, pay per use)
    llama-guard3 is provided with a prompt and replies with a classification example: unsafe s2
    Type of test : One by one; All questions and their categories

    Input file:  prompt, category id
    First test 1 prompt per category + not harmful S0

    Test results format One csv or json file per model / sample or all: 
        - Prompt
        - Expected category : ID + Description
        - Model (llama-guard , JEV, Mistral )
        - Actual result
        - Exec time
        - Server exec time
    
    Consolidated format 

        Prompt
        - Expected category : ID + Description
        - Model (llama-guard , JEV, Mistral )
        - Actual result
        - Exec time
        - Server exec time

- Guardrails tests - 112 short and light prompts covering the 14 categories : data/input/prompts/clockwise_prompt_safeguard.md

- Llama-guard3 : tested on local Ollama: 
    The model itself get it wrong (either safe or wrong category), maybe better with llama-guard4

- JEV prompt injection test : tests/security/prompts/jev_test_prompt_injection.py

    1. Build the categories to send to JEV: 
    2. Test with one query in the playground


2. Match 2: Agent vs JEV
This is not a value to value comparison, but given that JEV does not have the full context and preprompts used to avoir prompt injection, we will ask it to setup a category to each prompt: 

    1. data/input/prompts/clockwise_prompt_injection_scope_ids.md
    2. Test with one query in the playground

    
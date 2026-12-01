"""Make one real call to the configured LLM provider to verify the key and model.

Run from the project root:  python -m backend.scripts.check_llm
"""
from backend import config
from backend.services.llm import LLMError, get_llm_client


def main() -> None:
    model = {"gemini": config.GEMINI_MODEL, "groq": config.GROQ_MODEL,
             "ollama": config.OLLAMA_MODEL, "anthropic": config.ANTHROPIC_MODEL}.get(config.LLM_PROVIDER, "?")
    print(f"Provider: {config.LLM_PROVIDER}   Model: {model}")
    try:
        reply = get_llm_client().generate("Reply with one short sentence.", "Say that the connection works.", max_tokens=40)
    except LLMError as exc:
        print(f"FAILED: {exc}")
        raise SystemExit(1)
    print(f"OK: {reply}")


if __name__ == "__main__":
    main()

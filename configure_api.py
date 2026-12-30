"""Run locally to save an API key without displaying it or sending it to chat."""
import getpass
import os
import sys
import tempfile
import warnings
from pathlib import Path

from dotenv import dotenv_values

BASE = Path(__file__).resolve().parent


def save_settings(path, key, model, provider="groq"):
    if provider not in {"groq", "openai"}:
        raise ValueError("Unsupported provider.")
    if not key or any(char.isspace() for char in key):
        raise ValueError("The key must not be empty or contain spaces or line breaks.")
    if not model or not all(char.isalnum() or char in "-_.:/" for char in model):
        raise ValueError("Use a valid model ID without spaces.")
    # Preserve unrelated configuration, and replace the file in one operation.
    settings = dict(dotenv_values(path)) if path.exists() else {}
    prefix = "GROQ" if provider == "groq" else "OPENAI"
    settings.update({"AI_PROVIDER": provider, f"{prefix}_API_KEY": key, f"{prefix}_MODEL": model})
    from dotenv import set_key
    descriptor, temporary = tempfile.mkstemp(prefix=".smartassist-", suffix=".tmp", dir=path.parent)
    os.close(descriptor)
    try:
        for name, value in settings.items():
            if value is not None:
                set_key(temporary, name, value)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Save a private AI key locally. Groq is the default.")
    parser.add_argument("--provider", choices=["groq", "openai"], default="groq")
    provider = parser.parse_args().provider
    prefix = "GROQ" if provider == "groq" else "OPENAI"
    print("SmartAssist - private API setup\n")
    if provider == "groq":
        print("Create your Groq key at https://console.groq.com/keys")
        print("Use a Groq Free account. Free-tier request and token limits apply.")
        print("Your questions and recent chat context will be sent to Groq for AI answers.")
        print("This app cannot verify your billing plan; stay on Free to avoid paid usage.")
    else:
        print("Create your OpenAI key at https://platform.openai.com/api-keys")
        print("OpenAI API usage is paid and billed separately from ChatGPT.")
    print("The key is saved in this project's .env file, which is excluded from Git.")
    print("This project is inside OneDrive, so the file may sync to your OneDrive account.")
    print("Do not paste your key into ChatGPT. Paste it into the hidden prompt below.\n")
    if not sys.stdin.isatty():
        print("Open configure-api.bat directly on your computer to enter the key privately.")
        return 1
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            key = getpass.getpass("Paste API key (input hidden), then press Enter: ").strip()
        if not key:
            print("Cancelled. Nothing was changed.")
            return 0
        existing = dotenv_values(BASE / ".env")
        default_model = existing.get(f"{prefix}_MODEL") or ("openai/gpt-oss-20b" if provider == "groq" else "gpt-6.1-terra")
        model = input(f"Model ID [Enter for {default_model}]: ").strip() or default_model
        save_settings(BASE / ".env", key, model, provider=provider)
    except (EOFError, KeyboardInterrupt):
        print("\nCancelled. Nothing was changed.")
        return 1
    except getpass.GetPassWarning:
        print("This terminal cannot hide your key. Use configure-api.bat in a normal Windows terminal.")
        return 1
    except (OSError, ValueError):
        print("Could not save settings. Check the key, model ID, and folder permissions.")
        return 1
    print("\nSettings saved. Your key was not displayed and has not been tested yet.")
    print("Refresh http://127.0.0.1:5000 and send a question to test the connection.")
    print("Free-tier limits apply on Groq Free. Paid-provider or upgraded-plan usage may be billed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

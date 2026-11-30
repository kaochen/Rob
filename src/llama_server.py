import glob
import json
import os
import subprocess
import sys
import time
import urllib.request
import base64

import src.settings as settings

### Setup Localization
import gettext
gettext.install('messages', localedir='locales', names=['gettext'])


# --- CONFIGURATION ---
# Indiquez le chemin exact vers le fichier .gguf (ou le dossier le contenant)
def setup_settings_for_llama_server(settings_dict):

    #Create the base_url for the LLM server
    port = settings.read_setting("llm_server.port", settings_dict, default_value=8080)
    host = settings.read_setting("llm_server.host", settings_dict, default_value="localhost")
    settings_dict = settings.update_setting("llm_server.base_url", f"http://{host}:{port}/v1", settings_dict)
    settings.save_settings(settings_dict)
    model_path = settings.read_setting("llm_server.model_path", settings_dict)
    if not model_path:
        print("❌ Le chemin du modèle n'est pas défini dans settings.json.")
        sys.exit(1)
    if not os.path.exists(model_path):
        print(f"❌ Le fichier modèle est introuvable : {model_path}")
        sys.exit(1)
    return settings_dict


def resolve_model_file(path: str) -> str:
    """Trouve le fichier .gguf si un dossier a été fourni."""
    if os.path.isdir(path):
        gguf_files = glob.glob(os.path.join(path, "*.gguf"))
        if not gguf_files:
            raise FileNotFoundError(f"Aucun fichier .gguf trouvé dans le dossier : {path}")
        return gguf_files[0]
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Le fichier modèle est introuvable : {path}")
    return path

def wait_for_server(url: str, process: subprocess.Popen, timeout: int = 60) -> bool:
    """Attend que le serveur réponde ou s'arrête immédiatement si le processus crashe."""
    start_time = time.time()
    while time.time() - start_time < timeout:
        # Si le processus s'est arrêté tout seul (erreur), on arrête d'attendre
        if process.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(f"{url}/models") as response:
                if response.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False

def query_llama(base_url: str, prompt: str) -> str:
    endpoint = f"{base_url.rstrip('/')}/chat/completions"
    print(f"Envoi vers : {endpoint}")

    payload = {
        "messages": [
            {"role": "system", "content": "Tu es un assistant virtuel qui répond aux questions de manière concise et précise. Tu dois répondre uniquement en français."},
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.7,
        "max_tokens": 256
    }

    req = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    with urllib.request.urlopen(req) as response:
        raw_body = response.read().decode("utf-8")
        result = json.loads(raw_body)
        return result["choices"][0]["message"]["content"]

# Query the Llama server for a response based on the conversation history
def query_llama_with_history(base_url: str, conversation_history: list) -> str:
    endpoint = f"{base_url.rstrip('/')}/chat/completions"
    print(f"Envoi vers : {endpoint}")

    payload = {
        "messages": conversation_history,
        "temperature": 0.7,
        "max_tokens": 256
    }
    req = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    with urllib.request.urlopen(req) as response:
        raw_body = response.read().decode("utf-8")
        result = json.loads(raw_body)
        return result["choices"][0]["message"]["content"]


#use the Llama server to generate a response based on the conversation history
def generate_response(base_url: str, conversation_history: list) -> tuple:
    print("💭 Thinking...")
    try:
        resp = query_llama_with_history(base_url, conversation_history)
        conversation_history.append({'role': 'assistant', 'content': resp})
        return resp, conversation_history
    except Exception as e:
        print(f"❌ LLM Error: {e}")
        response = _("I'm sorry, I had trouble processing that.")
        return response, conversation_history

def append_user_message(conversation_history: list, user_text: str) -> list:
    conversation_history.append({'role': 'user', 'content': user_text})
    return conversation_history

def init_conversation_history(conversation_history: list) -> list:
    
    if not conversation_history:
        conversation_history = build_initial_history()
    return conversation_history

def build_initial_history() -> list[dict[str, str]]:
    system_prompt = _(
        "You are a voice assistant. Your responses are strictly intended for a Text-to-Speech engine. "
        "ABSOLUTE RULE: Write out all numbers, dates, times, percentages, and Roman numerals in full words. "
        "Never use digits (0-9), mathematical or special symbols, or emojis."
        "Only respond in English, and ensure your answers are concise and precise."
    )

    # Note aux traducteurs extraite automatiquement par xgettext :
    # TRANSLATORS: Adapt the date and number phrasing naturally for the target language's TTS.
    few_shot_user = _("When did the Apollo 11 mission land on the Moon, and how long did it take?")
    few_shot_assistant = _(
        "The Apollo eleven mission landed on the Moon on July twentieth, nineteen sixty-nine. "
        "The journey took approximately seventy-six hours."
    )

    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": few_shot_user},
        {"role": "assistant", "content": few_shot_assistant},
    ]

#Print the conversation history for debugging purposes
def print_conversation_history(conversation_history):
    print("\n📜 Conversation History:")
    for msg in conversation_history:
        role = "You" if msg['role'] == 'user' else "Assistant"
        print(f"{role}: {msg['content']}")

#Init Llama server
def init_llama_server(settings_dict):
    settings_dict = setup_settings_for_llama_server(settings_dict)
    model_file = resolve_model_file(settings.read_setting("llm_server.model_path", settings_dict))
    mmproj_file = resolve_model_file(settings.read_setting("llm_server.mmproj_path", settings_dict))
    host = settings.read_setting("llm_server.host", settings_dict, default_value="localhost")
    port = settings.read_setting("llm_server.port", settings_dict, default_value=8080)
    base_url = settings.read_setting("llm_server.base_url", settings_dict, default_value=f"http://{host}:{port}/v1")

    #FIXME: LLAMA_SERVER_BIN should be configurable in settings.json
    LLAMA_SERVER_BIN = settings.read_setting("llm_server.bin_path", settings_dict, default_value="./bin/llama.cpp/build/bin/llama-server")

    cmd = [
        LLAMA_SERVER_BIN,
        "--model", model_file,
        "--mmproj", mmproj_file,
        "--host", host,
        "--port", str(port),
        "-c", "4096",
        "-ngl", "99",
    ]

    # Log output to console if debug mode is enabled, otherwise suppress it
    stdout = sys.stdout if os.environ.get("settings.llm_server.debug") == "1" else subprocess.DEVNULL
    server_process = subprocess.Popen(cmd, stdout=stdout, stderr=subprocess.DEVNULL)
    print(f"Lancement de : {' '.join(cmd)}")

    try:
        if not wait_for_server(base_url, server_process):
            raise RuntimeError("Server did not start successfully or crashed.")
        
        print(f"✅ Llama server is running at {base_url}")
        #test a simple query to the server
        reponse = query_llama(base_url, "What time is it?")
        print("\nResponse:\n", reponse)

    except Exception as e:
        print(f"Initialization of Llama server failed: {e}")
        server_process.terminate()
        sys.exit(1)
    
    return server_process


def shutdown_llama_server(server_process):
    print("\nArrêt du serveur...")
    server_process.terminate()



## Transcription audio via le serveur Llama for future use
def transcribe_voice(base_url: str, chemin_audio: str, consigne: str = "Transcribe exactly what you hear in the audio.") -> str:
    # Encode audio file to base64 and send it to the Llama server for transcription
    with open(chemin_audio, "rb") as f:
        audio_b64 = base64.b64encode(f.read()).decode("utf-8")

    payload = {
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": consigne},
                    {
                        "type": "input_audio",
                        "input_audio": {
                            "data": audio_b64,
                            "format": "wav"  # ou "mp3" selon votre fichier
                        }
                    }
                ]
            }
        ],
        "temperature": 0.2,  # Température basse recommandée pour de la transcription fidèle
        "max_tokens": 512
    }

    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    with urllib.request.urlopen(req, timeout=60) as response:
        result = json.loads(response.read().decode("utf-8"))
        return result["choices"][0]["message"]["content"]
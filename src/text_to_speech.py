import os
import sys
import numpy as np
import scipy.signal
import soundfile as sf
import sounddevice as sd
import torch
from pocket_tts import TTSModel, export_model_state


def init_text_to_speech(model="jean", lang="french_24l"):
    """Initialize Pocket-TTS model and load or export the target voice state."""
    print(_("  Initializing Text-to-Speech with the voice of model '{model}'...").format(model=model))
    try:
        # Keep default decoding steps to ensure clear, artifact-free audio synthesis
        tts = TTSModel.load_model(language=lang)

        if not torch.cuda.is_available():
            msg = _("CUDA is not available. TTS synthesis may be slow.")
            torch.set_num_threads(1)
            print(f"⚠️ {msg}")
        else:
            tts.to("cuda")
            msg = _("CUDA is available. TTS synthesis should be faster.")
            print(f"✅ {msg}")

        # Handle custom .wav audio prompts vs. built-in voice presets (e.g., "jean", "alba")
        if model and model.endswith(".wav"):
            os.makedirs("data/voices", exist_ok=True)
            filename = os.path.basename(model)
            voice_state_path = os.path.join("data/voices", filename.replace(".wav", ".safetensors"))
            if not os.path.exists(voice_state_path):
                print(f"⚠️  Voice state file '{voice_state_path}' not found. Exporting from audio prompt...")
                voice_state = tts.get_state_for_audio_prompt(model)
                export_model_state(voice_state, voice_state_path)
                print(f"✅ Voice state exported to '{voice_state_path}'")
            else:
                print(f"✅ Voice state file '{voice_state_path}' already exists. Using it.")
                voice_state = tts.get_state_for_audio_prompt(voice_state_path)
        else:
            # Load built-in voice preset
            voice_state = tts.get_state_for_audio_prompt(model or "jean")

        msg = _("Text-to-Speech is up and running!")
        print(f"✅ {msg}\n")
        return tts, voice_state

    except Exception as e:
        msg = _("Failed to load TTS model")
        print(f"❌ {msg}: {e}")
        sys.exit(1)


def synthesize_and_play(text, voice=None, target_sr=None, device=None):
    #skip synthesis if text is empty or None
    if text is None or text.strip() == "":
        print("⚠️  No text provided for synthesis. Skipping TTS.")
        return
    
    """Synthesize text to speech in 24-bit PCM at the device's native sample rate and play it."""
    tts, voice_state = voice if voice else init_text_to_speech()
    sr_origin = int(tts.sample_rate)  # 24000 Hz by default

    # Auto-detect the default output device's native sample rate if not explicitly provided
    if target_sr is None:
        device_info = sd.query_devices(kind="output")
        target_sr = int(device_info["default_samplerate"])

    # Ensure the text ends with a punctuation mark for natural prosody
    if not text.endswith((".", "!", "?")):
        text += "."

    try:
        # 1. Generate raw audio tensor and convert to 1D float32 NumPy array
        voice_message = tts.generate_audio(voice_state, text)
        audio = voice_message.detach().cpu().numpy().astype(np.float32)

        # 2. Resample using polyphase filtering if target sample rate differs from source
        if target_sr != sr_origin:
            gcd = np.gcd(target_sr, sr_origin)
            audio = scipy.signal.resample_poly(
                audio, target_sr // gcd, sr_origin // gcd
            ).astype(np.float32)

        # 3. Prevent clipping by normalizing only if peak amplitude exceeds 1.0
        max_val = np.max(np.abs(audio))
        if max_val > 1.0:
            audio = audio / max_val

        # 4. Save as 24-bit PCM WAV file using soundfile
        sf.write("output.wav", audio, target_sr, subtype="PCM_24")

        # 5. Read back via soundfile and play through the default speakers
        data, samplerate = sf.read("output.wav", dtype="float32")
        device = device if device is not None else sd.default.device[1]  # Default output device
        print(f"▶️  Playing synthesized speech at {samplerate} Hz on device {device}...")
        sd.play(data, samplerate, device=device)
        sd.wait()

    except Exception as e:
        msg = _("Error during TTS synthesis")
        print(f"❌ {msg}: {e}")
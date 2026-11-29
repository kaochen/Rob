# Rob — A voice chat experiment to learn IA principles




## Step 1 — Audio, Bluetooth & Chatbot Base

### 1) System packages

~~~bash
# Update system packages
sudo apt update
sudo apt full-upgrade

# Core tools, audio stack, BT, and TTS
sudo apt install -y \
  git python3-venv python3-pip \
  python3-gpiozero python3-rpi.gpio \
  pipewire pipewire-pulse wireplumber \
  make build-essential libssl-dev zlib1g-dev \
  libbz2-dev libreadline-dev libsqlite3-dev wget curl llvm \
  libncurses5-dev libncursesw5-dev xz-utils tk-dev libffi-dev \
  liblzma-dev python3-openssl

# Add user to audio group for device permissions
sudo usermod -aG audio $USER



# Reboot for group membership to take effect
sudo reboot
~~~

> After reboot, log back in and continue.

### 2) Speaker Setup

~~~bash
# List PipeWire nodes; note your speaker's Sink ID
wpctl status

# Set default output (replace <sink-id> with the ID you noted)
wpctl set-default <sink-id>

# Test sound output
pw-play /usr/share/sounds/alsa/Front_Center.wav
~~~

---

### 4) USB microphone setup

~~~bash
# Plug in the USB mic, then list audio Sources
wpctl status

# Note the Source ID for your USB mic (e.g., 66) and set it as default:
wpctl set-default <source-id>

# Quick record test from the default source
pw-record --rate 44100 --channels 1 test.wav
# Speak ~3 seconds, then Ctrl+C

# Play back through default sink (BT speaker)
pw-play test.wav
~~~

---

### 5) Project & Python deps
#### 5.1 Install :
~~~bash
git clone https://github.com/kaochen/Rob
cd Rob
~~~
Create a virtual environnement for installing software with "pip"
~~~bash
python3 -m venv .venv
source .venv/bin/activate
~~~

# Upgrade pip and install packages
~~~bash
pip install --upgrade pip
pip install faster-whisper numpy 
# Optional: thread tuning for Faster-Whisper (shell startup)
echo 'export OMP_NUM_THREADS=4' >> ~/.bashrc
source ~/.bashrc
## source .venv/bin/activate ???
~~~
#### 5.2 Whisper test :
https://github.com/openai/whisper

Record 10 seconds of voice:
~~~bash
#record your voice from your microphone
arecord --format=cd file.wav -d 10

#Send record to whisper using an specific language:
whisper file.wav --model small --language fr --fp16 False
cat file.txt 
Je suis en train de tester, on va voir ce qui se passe.
~~~
---

### 6) Install llama server
#### 6.1) Install

~~~bash
sudo apt install -y nvidia-cuda-toolkit
git clone https://github.com/ggml-org/llama.cpp
cd llama.cpp
cmake -B build -DGGML_CUDA=ON   # Discard -DGGML_CUDA=ON if you only use CPU
cmake --build build --config Release --target llama-server -j$(nproc)
~~~

If build for cuda failed, you can try with gcc12
~~~bash
sudo apt update
sudo apt install -y gcc-12 g++-12

rm -rf build
cmake -B build -DGGML_CUDA=ON \
  -DCMAKE_C_COMPILER=gcc-12 \
  -DCMAKE_CXX_COMPILER=g++-12 \
  -DCMAKE_CUDA_HOST_COMPILER=g++-12

cmake --build build --config Release --target llama-server -j$(nproc)
~~~
or download precompiled file here:
https://github.com/ggml-org/llama.cpp/releases

**Warning** Adjust lhe path to the llama_server into the settings file



Download a gguf model file from the https://huggingface.co/ggml-org
Basic test are made with:
https://huggingface.co/ggml-org/gemma-4-E2B-it-GGUF/blob/main/gemma-4-E2B-it-Q4_0.gguf

Place the model in the data/models folder
and indicate the gguf file name in the settings.json file: gemma-4-E2B-it-Q4_0.gguf

In the llm_server part :
~~~json
 "llm_server": {
        "host": "localhost",
        "port": 8000,
        "model_path": "./data/models/gemma-4-E2B-it-Q4_0.gguf",
        "base_url": "http://localhost:8000/v1",
        "debug": "1"
    }
~~~

You can tweak the port and adress. For now, it will start the server only localy.
FIXME : Need a option, if a llama_server is already reachable on the network.


### 7) Run `chatbot.py`

~~~bash
python ./chatbot.py
~~~


## Localization :

Init your language the first time (example for French ):
~~~bash
msginit -l fr -o ./locales/fr/LC_MESSAGES/messages.po -i ./locales/messages.pot
~~~
When a change occured in the code, or you updated the messages.po file
~~~bash
sh ./locales/updateTranslation.sh fr
~~~

If you want to test a specific language :

#### Pour le français :
~~~bash
export LANG=fr_FR.UTF-8
python3 chatbot.py
~~~
#### Para español :
~~~bash
export LANG=es_ES.UTF-8
python3 chatbot.py
~~~
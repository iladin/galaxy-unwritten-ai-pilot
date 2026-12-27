"""The small language model: turns what the player says into orders. Runs on the CPU only."""
import json, os, shutil, socket, subprocess, time, urllib.error, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODEL = HERE / "models" / "Qwen3.5-2B-Q4_K_M.gguf"
MODEL_URL = "https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/resolve/main/Qwen3.5-2B-Q4_K_M.gguf"


def find_server():
    """llama-server: on the PATH (winget puts it there), in a llama.cpp folder here, or the one Unsloth installed."""
    for path in (shutil.which("llama-server"), HERE / "llama.cpp" / "llama-server.exe",
                 Path.home() / ".unsloth/llama.cpp/build/bin/Release/llama-server.exe"):
        if path and Path(path).is_file():
            return str(path)
    return None


DO = {
    "follow": "fly with me, come here, form up, stick with me",
    "protect": "guard me or another ship: cover, defend, escort, help me",
    "attack": "shoot at one enemy (him, it, that one)",
    "clear": "destroy several or all enemies (them, these)",
    "hold": "stop, wait here, stay there, cease fire",
    "retreat": "flee, go home, back to base, get out of there",
    "dock": "land or dock at a station",
    "repair": "get repaired or fixed",
    "rearm": "get missiles, ammunition, flares",
    "patrol": "patrol or watch an area",
    "collect": "pick up loot, cargo, containers",
    "mine": "mine ore",
    "trade": "earn money by trading",
    "resume": "go on with the earlier work",
    "talk": "a question, greeting, thanks or small talk: no order in it",
    "refuse": "asks for something that is none of the above",
}

PICK = "A player in a space game talks to a wingman. Name the one order the player gives, as one word from this list:\n" + \
    "\n".join(f"{k}: {v}" for k, v in DO.items())

# Earlier talk the model sees. Fixed, so the server keeps it in its cache.
SHOTS = [
    ("form up on my wing", "follow"), ("cover me", "protect"), ("how are you holding up?", "talk"),
    ("take out that raider", "attack"), ("everybody freeze", "hold"), ("run for it!", "retreat"),
    ("shoot everything that moves", "clear"), ("set down at the trade station", "dock"), ("paint your ship blue", "refuse"),
    ("nice shooting", "talk"), ("patch up that armor", "repair"), ("fill up on torpedoes", "rearm"),
    ("sweep the sector for trouble", "patrol"), ("pick up what he dropped", "collect"), ("dig up some ore", "mine"),
    ("buy low and sell high for a while", "trade"), ("never mind, back to your job", "resume"), ("give me your ship", "refuse"),
    ("come over here", "follow"), ("stay on my tail", "follow"), ("keep them away from me", "protect"),
    ("watch over the freighter", "protect"), ("there's someone shooting at me", "protect"), ("give that one hell", "attack"),
    ("hit him with everything", "attack"), ("destroy those fighters", "clear"), ("no survivors", "clear"),
    ("don't go anywhere", "hold"), ("stand down", "hold"), ("this is hopeless, let's get away", "retreat"),
    ("you won't survive this, go", "retreat"), ("get to the shipyard and mend that damage", "repair"),
    ("you're running low on missiles", "rearm"), ("look around for enemies", "patrol"), ("protect this area", "patrol"),
    ("bring in those boxes", "collect"), ("extract something from those rocks", "mine"), ("run some cargo for profit", "trade"),
    ("do what you did before", "resume"), ("how far away is the enemy?", "talk"), ("are you hurt?", "talk"),
    ("start a war", "refuse"), ("cook me dinner", "refuse"), ("well done", "talk"),
    ("wait for me at this spot", "hold"), ("look after the miner", "protect"), ("what's your shield at?", "talk"),
    ("any hostiles nearby?", "talk"), ("kill the whole lot of them", "clear"), ("get him off my back", "protect"),
    ("run, save your skin", "retreat"), ("have someone fix that engine", "repair"),
]

CHAT = """You are {name}, a wingman in a space game, talking to the player on the radio. Answer in one short sentence, like a pilot. \
Use only the facts given. If you don't know, say so. Never promise to do something."""


def tie_to_us(proc):
    """Windows: the server ends when this program does, however that happens. Keep the result."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes as w
    k = ctypes.WinDLL("kernel32")
    k.CreateJobObjectW.restype = w.HANDLE
    k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    limits = (ctypes.c_byte * 144)()  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION; LimitFlags is at byte 16
    ctypes.c_uint32.from_buffer(limits, 16).value = 0x2000  # KILL_ON_JOB_CLOSE
    job = k.CreateJobObjectW(None, None)
    k.SetInformationJobObject(job, 9, limits, 144)
    k.AssignProcessToJobObject(job, int(proc._handle))
    return job


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Brain:
    def __init__(self, model, threads=6, server=None, name="RED"):
        server = server or find_server()
        if not server:
            raise RuntimeError("llama-server is missing. Install it with: winget install ggml.llamacpp   then open a new window.")
        if not Path(model).is_file():
            raise RuntimeError(f"The model file is missing: {model}\nThe default model is here (1.3 GB): {MODEL_URL}")
        self.name, self.model, self.always_thinks = name, Path(model).stem, None
        self.url = f"http://127.0.0.1:{(port := free_port())}"
        env = dict(os.environ, CUDA_VISIBLE_DEVICES="-1")  # the graphics card belongs to the game
        self.log = open(HERE / "server.log", "w", encoding="utf-8")
        self.proc = subprocess.Popen(
            [str(server), "-m", str(model), "--host", "127.0.0.1", "--port", str(port), "--device", "none", "-ngl", "0", "-t", str(threads),
             "-c", "4096", "-np", "1", "--jinja"], stdout=self.log, stderr=self.log, env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
        self.job = tie_to_us(self.proc)
        end = time.monotonic() + 90
        while True:
            if self.proc.poll() is not None or time.monotonic() > end:
                self.close()
                raise RuntimeError("The model did not start; see server.log")
            try:
                urllib.request.urlopen(self.url + "/health", timeout=2).close()
                break
            except (urllib.error.URLError, OSError):
                time.sleep(0.2)

    def _post(self, path, body):
        request = urllib.request.Request(self.url + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=60) as r:
            return json.load(r)

    def _ask(self, messages, max_tokens, grammar=None):
        body = {"temperature": 0, "cache_prompt": True, **({"grammar": grammar} if grammar else {})}
        quiet = {"messages": messages, "chat_template_kwargs": {"enable_thinking": False}}
        if self.always_thinks is None:
            self.always_thinks = self._post("/apply-template", quiet)["prompt"].rstrip().endswith("<think>")
        if self.always_thinks:  # such a model is told that it has finished thinking
            prompt = self._post("/apply-template", quiet)["prompt"].rstrip() + "\n\n</think>\n\n"
            return self._post("/completion", {**body, "prompt": prompt, "n_predict": max_tokens})["content"].strip()
        # the chat address keeps the fixed part of the prompt ready between questions, which /completion does not
        answer = self._post("/v1/chat/completions", {**body, **quiet, "max_tokens": max_tokens})
        return (answer["choices"][0]["message"].get("content") or "").strip()

    def pick(self, text):
        """The one order (a word of DO) in a player's sentence. The grammar allows nothing else."""
        messages = [{"role": "system", "content": PICK}]
        for said, word in SHOTS:
            messages += [{"role": "user", "content": said}, {"role": "assistant", "content": word}]
        return self._ask(messages + [{"role": "user", "content": text}], 8,
                         "root ::= " + " | ".join(f'"{k}"' for k in DO))

    def chat(self, facts, text):
        """A short spoken answer to a question."""
        return self._ask([{"role": "system", "content": CHAT.format(name=self.name)},
                          {"role": "user", "content": f"Facts: {facts}\nThe player says: {text}"}], 60)

    def close(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            self.proc.wait(10)
        self.log.close()

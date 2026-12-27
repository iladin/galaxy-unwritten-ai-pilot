"""An AI companion for Galaxy Unwritten that runs on this computer's processor: no cloud, no graphics memory.

Fast reflexes (retreat, defend) are plain code. A small language model turns what you say into orders.
Everything it is told and does is written to recordings\\*.jsonl, for tuning or training a model later.
"""
import argparse, concurrent.futures, ctypes, json, os, sys, threading, time, urllib.error
from pathlib import Path

from brain import MODEL, Brain
from link import GAME, LinkError, PilotLink, Released
from orders import understand

HERE = Path(__file__).resolve().parent

# reflexes, all in per cent and km
FLEE_SHIELD, FLEE_ARMOR, FLEE_HULL = 10, 70, 80   # shield gone and armor or hull below this: retreat
SWARM, SWARM_SHIELD = 3, 40   # this many enemies near: retreat already at this shield
DANGER_KM = 10        # an enemy this near counts for fleeing and defending
SAFE_SHIELD = 80      # a ship that fled comes back with this much shield and no enemy near
QUIET_SECONDS = 30    # game seconds without a shot at the player before escorts go back to following

GAME_ORDER = {"clear": "clear_area", "mine": "auto_mine", "trade": "auto_trade", "resume": "continue"}
DONE = {"follow": "forming up on you", "protect": "covering {t}", "attack": "attacking {t}", "clear": "going after all of them",
        "hold": "holding position", "retreat": "breaking off", "dock": "heading for {t}", "repair": "going for repairs",
        "rearm": "going to rearm", "patrol": "patrolling", "collect": "picking it up", "mine": "going mining",
        "trade": "going trading", "resume": "back to work"}


def reason(problem):
    """The game's refusal, short enough to say."""
    text = problem.replace("the player lets you spend", "you let me spend").replace(" of the company's money now", "")
    return text.replace("That costs", "it costs").replace("That ship", "it").split(": there is nothing")[0].split(". ")[0].rstrip(".")


def km(a, b):
    return sum((a[k] - b[k]) ** 2 for k in "xyz") ** 0.5


class View:
    """One reading of the game, as the pilot needs it."""

    def __init__(self, state):
        self.time = state.get("time", 0)
        self.me = state.get("player_ship") or {}
        self.led = state.get("led_ships", [])
        self.others = state.get("other_companions") or []
        self.may_spend = (state.get("player") or {}).get("you_may_spend") or 0
        self.enemies, self.stations = [], []
        for place in state.get("places", []):
            sector = place["sector"]["id"]
            self.enemies += [dict(s, sector=sector) for s in place.get("ships", []) if s.get("stance") == "hostile"]
            self.stations += [dict(s, sector=sector) for s in place.get("stations", []) if s.get("stance") != "hostile"]

    def near(self, ship, things):
        """Things in the ship's sector, nearest first, as (km, thing)."""
        return sorted(((km(ship, t), t) for t in things if t["sector"] == ship.get("sector")), key=lambda p: p[0])

    def names(self):
        here = self.me if self.me else (self.led[0] if self.led else None)
        near = lambda things: [t["name"] for _, t in self.near(here, things)] if here else []
        return {"ships": [s["name"] for s in self.led], "enemies": near(self.enemies)[:8], "stations": near(self.stations)[:8]}

    def facts(self):
        def ship(s):
            return f"{s['name']}: hull {s.get('hull')}%, shield {s.get('shield')}%, {(s.get('doing') or 'idle').split('  ')[0].lower()}"
        enemies = [f"{t['name']} at {d:.1f} km" for d, t in self.near(self.me, self.enemies)[:4]] if self.me else []
        return (f"Your ships: {'; '.join(map(ship, self.led)) or 'none'}. The player's ship: hull {self.me.get('hull')}%, "
                f"shield {self.me.get('shield')}%. Sector: {self.me.get('sector_name')}. Enemies near: {', '.join(enemies) or 'none'}.")


class Pilot:
    def __init__(self, link, brain, record):
        self.link, self.brain, self.record = link, brain, record
        self.standing = {}     # ship id -> the action the player asked of it last
        self.fled = set()
        self.escorting = set()  # ships sent to cover the player by reflex
        self.player_hit = None
        self.rest = {}          # ship id -> game time before which a refused reflex is not tried again
        self.worker = concurrent.futures.ThreadPoolExecutor(1)
        self.thinking = []     # (future, what was said, the view then, when)

    def note(self, kind, **data):
        self.record.write(json.dumps({"at": round(time.time(), 2), "kind": kind, **data}, ensure_ascii=False) + "\n")
        self.record.flush()

    def say(self, text):
        print(f"  {self.brain.name}: {text}", flush=True)
        try:
            self.link.call("say", text=text[:230])
        except Released:
            raise
        except LinkError as problem:  # silent while the player is on the radio
            self.note("say_refused", text=text, why=str(problem))

    def order(self, ship, do, view, target=None, why="player"):
        """-> None if the game took the order, else its reason."""
        args = {"order": GAME_ORDER.get(do, do), "ship": ship["id"]}
        if do == "clear":
            args.update(x=view.me["x"], y=view.me["y"], z=view.me["z"], sector=view.me["sector"])
        elif do == "dock":
            args["station"] = target["id"]
        elif target:
            args["target"] = target["id"]
        try:
            self.link.call("order", **args)
            problem = None
        except Released:
            raise
        except LinkError as e:
            problem = str(e)
            if why == "reflex":
                self.rest[ship["id"]] = view.time + 15
        print(f"  [{why}] {ship['name']}: {do}{' ' + target['name'] if target else ''}{' - refused: ' + problem if problem else ''}", flush=True)
        self.note("order", why=why, order=args, ship=ship["name"], refused=problem)
        return problem

    # --- reflexes: no model, every couple of seconds -----------------------------------------------------------

    def reflexes(self, view, events):
        led = {s["id"]: s for s in view.led}
        self.fled &= led.keys()
        self.escorting &= led.keys()
        hit = {e.get("ship") for e in events if e.get("event") == "under_fire"}
        if any(e.get("event") == "player_under_fire" for e in events):
            self.player_hit = view.time

        for ship in view.led:
            if self.rest.get(ship["id"], 0) > view.time:
                continue
            danger = [t for d, t in view.near(ship, view.enemies) if d <= DANGER_KM]
            doing = ship.get("doing") or ""
            if ship["id"] in self.fled:
                if not danger and ship.get("shield", 0) >= SAFE_SHIELD:
                    self.come_back(ship, view)
                continue
            weak = ship.get("shield", 100) <= FLEE_SHIELD and (ship.get("armor", 100) <= FLEE_ARMOR or ship.get("hull", 100) <= FLEE_HULL)
            swarmed = len(danger) >= SWARM and ship.get("shield", 100) <= SWARM_SHIELD
            if (weak or swarmed) and danger and not doing.startswith("Docked"):
                if not self.order(ship, "retreat", view, why="reflex"):
                    self.fled.add(ship["id"])
                    self.escorting.discard(ship["id"])
                    self.say(f"{ship['name']} is taking too much fire, breaking off.")
                continue
            told = self.standing.get(ship["id"])
            idle = (ship.get("order") or "").startswith(("Hold", "No orders", "Follow")) and not doing.startswith(("Docked", "Engaging"))
            if told not in (None, "follow") or not idle or not danger:
                continue  # it has work of its own, or was told to stay out of it
            if self.player_hit == view.time and view.me:
                if not self.order(ship, "protect", view, view.me, "reflex"):
                    self.escorting.add(ship["id"])
                    self.say(f"{ship['name']} is covering you.")
            elif ship["id"] in hit:
                self.order(ship, "attack", view, danger[0], "reflex")

        if self.escorting and view.time - (self.player_hit or 0) > QUIET_SECONDS and view.me:
            if not [1 for d, _ in view.near(view.me, view.enemies) if d <= DANGER_KM]:
                for i in list(self.escorting):
                    self.order(led[i], "follow", view, view.me, "reflex")
                self.escorting.clear()

    def come_back(self, ship, view):
        if ship.get("hull", 100) < 80 and view.may_spend > 0:
            if not self.order(ship, "repair", view, why="reflex"):
                self.fled.discard(ship["id"])
                self.standing[ship["id"]] = "repair"
                return
        if view.me and not self.order(ship, "follow", view, view.me, "reflex"):
            self.fled.discard(ship["id"])
            self.say(f"{ship['name']} is back with you.")

    # --- what the player says: the model, in the background so that reflexes never wait for it -------------------

    def hear(self, text, view):
        print(f"  You: {text}", flush=True)

        def think():
            found = understand(text, view.names(), self.brain.pick, self.brain.name)
            talk = None
            if all(do == "talk" for _, do, _ in found):
                talk = self.brain.chat(view.facts(), text)
            return found, talk
        self.thinking.append((self.worker.submit(think), text, view, time.perf_counter()))

    def answer(self, view):
        """Carries out what the model has made of the oldest line, once it is ready."""
        while self.thinking and self.thinking[0][0].done():
            future, text, then, start = self.thinking.pop(0)
            try:
                found, talk = future.result()
            except (OSError, urllib.error.URLError, ValueError, KeyError) as problem:
                self.note("model_failed", text=text, why=str(problem))
                self.say("Say again? You broke up.")
                continue
            self.note("heard", text=text, names=then.names(), facts=then.facts(), found=found, talk=talk,
                      seconds=round(time.perf_counter() - start, 2), model=self.brain.model)
            if talk:
                self.say(talk)
                continue
            lines = [self.carry_out(who, do, target, view) for who, do, target in found if do != "talk"]
            self.say(" ".join(lines))

    def carry_out(self, who, do, target, view):
        if do == "refuse":
            return "Sorry, that's not something I can do."
        ships = [s for s in view.led if who == "all" or s["name"] == who]
        if not ships:
            return "I have no ship to do that. Entrust one to me first."
        done, problems, called = [], [], ""
        for ship in ships:
            thing = self.find(do, target, ship, view)
            if thing is None and do in ("follow", "protect", "attack", "dock"):
                problems.append((ship["name"], {"attack": "no enemy in reach", "dock": "no station here"}.get(do, "I can't see your ship")))
                continue
            problem = self.order(ship, do, view, thing)
            if problem:
                problems.append((ship["name"], reason(problem)))
                continue
            done.append(ship["name"])
            called = "you" if thing and thing["id"] == view.me.get("id") else (thing or {}).get("name", "")
            self.standing[ship["id"]] = do
            self.fled.discard(ship["id"])
            self.escorting.discard(ship["id"])
        line = ""
        if done:
            line = f"{' and '.join(dict.fromkeys(done)) if len(done) < 3 else 'All ships'} {DONE[do].format(t=called)}."
        for why in dict.fromkeys(w for _, w in problems):
            line += f" {' and '.join(n for n, w in problems if w == why)} can't {do}: {why}."
        return line.strip()

    def find(self, do, target, ship, view):
        if do == "follow":
            return view.me or None
        if do == "protect":
            return next((s for s in view.led if s["name"] == target), None) or view.me or None
        if do in ("attack", "dock"):
            near = [t for _, t in view.near(ship, view.enemies if do == "attack" else view.stations)]
            return next((t for t in near if t["name"] == target), near[0] if near else None)
        return None

    # --- the watch ----------------------------------------------------------------------------------------------

    def watch(self, stop):
        self.say(f"{self.brain.name} on station. Ready when you are.")
        while not stop.is_set():
            busy = bool(self.thinking)
            heard = self.link.call("wait", seconds=0.2 if busy else 2)
            events = heard.get("events", [])
            if events:
                self.note("events", events=events)
            view = View(self.link.call("state")["state"])
            self.reflexes(view, events)
            for e in events:
                if e.get("event") != "chat" or not e.get("text"):
                    continue
                if not e.get("may_command") or e.get("to") not in (None, "you", "open") or (e.get("to") == "open" and view.others):
                    continue
                self.hear(e["text"], view)
            self.answer(view)


def on_console_close(stop, done):
    """Windows ends the program when its window is closed; hold that until the seat is given back."""
    if os.name != "nt":
        return None

    @ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_uint)
    def handler(kind):
        if kind == 0:  # Ctrl+C: Python's own way
            return 0
        stop.set()
        done.wait(4)
        return 0
    ctypes.windll.kernel32.SetConsoleCtrlHandler(None, 0)  # some shells start programs deaf to Ctrl+C
    ctypes.windll.kernel32.SetConsoleCtrlHandler(handler, 1)
    return handler


def main():
    p = argparse.ArgumentParser(description="A local AI companion for Galaxy Unwritten.")
    p.add_argument("--name", default="RED", help="the companion's name in the game (default: RED)")
    p.add_argument("--model", default=str(MODEL), help="a .gguf model file")
    p.add_argument("--threads", type=int, default=6, help="processor threads for the model")
    p.add_argument("--server", help="path of llama-server.exe (default: found by itself)")
    p.add_argument("--tool", default=os.path.join(GAME, "gu_modder.exe"), help="path of gu_modder.exe")
    args = p.parse_args()
    stop, done = threading.Event(), threading.Event()
    keep = on_console_close(stop, done)
    (HERE / "recordings").mkdir(exist_ok=True)
    print("Loading the model...", flush=True)
    try:
        brain = Brain(args.model, args.threads, args.server, args.name)
    except RuntimeError as problem:
        return str(problem)
    link = None
    said = None
    try:
        brain.pick("radio check")  # reads the fixed part of the prompt now, not at your first order
        print(f"{brain.model} is ready on the processor. Ctrl+C stops it.", flush=True)
        with open(HERE / "recordings" / time.strftime("%Y%m%d-%H%M%S.jsonl"), "w", encoding="utf-8") as record:
            while not stop.is_set():
                seated = False
                try:
                    link = link or PilotLink(args.tool)
                    link.call("take_pilot", pilot=args.name)
                    seated, said = True, None
                    print(f"Flying as {args.name}.", flush=True)
                    Pilot(link, brain, record).watch(stop)
                except (LinkError, OSError) as problem:
                    if str(problem) != said:
                        said = str(problem)
                        print(f"Waiting for the game: {said}\n  In the game press P, open AI companions, and take on a "
                              f"companion named {args.name}.", flush=True)
                    if link and link.proc.poll() is not None:
                        link = None
                    stop.wait(5)
                finally:
                    if seated and link:
                        try:
                            link.call("release_pilot")
                        except LinkError:
                            pass
    except KeyboardInterrupt:
        pass
    finally:
        if link:
            link.close()
        brain.close()
        done.set()


if __name__ == "__main__":
    sys.exit(main())

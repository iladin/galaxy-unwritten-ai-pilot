"""Checks of the reflexes and the order parser without the game or a model: python test_pilot.py"""
import io, unittest
from link import LinkError
from orders import understand
from pilot import Pilot, View

ME = {"id": 1, "name": "Wayfarer", "x": 0, "y": 0, "z": 0, "sector": 5, "sector_name": "Here", "hull": 100, "shield": 100}


def state(time, ship, enemies=1, spend=0):
    led = {"id": 2, "name": "Lancer", "x": 1, "y": 0, "z": 0, "sector": 5, "hull": 100, "armor": 100, "shield": 100,
           "doing": "Following", "order": "Follow me", **ship}
    foes = [{"id": 10 + i, "name": f"Raider {i}", "stance": "hostile", "x": 2 + i, "y": 0, "z": 0} for i in range(enemies)]
    return View({"time": time, "player_ship": ME, "led_ships": [led], "player": {"you_may_spend": spend},
                 "places": [{"sector": {"id": 5}, "ships": foes, "stations": []}]})


class Link:
    def __init__(self, refuse=()):
        self.orders, self.refuse = [], refuse

    def call(self, tool, **args):
        if tool == "order":
            self.orders.append(args["order"])
            if args["order"] in self.refuse:
                raise LinkError("no")
        return {}


class Brain:
    name = "RED"


class Reflexes(unittest.TestCase):
    def pilot(self, refuse=()):
        return Pilot(Link(refuse), Brain, io.StringIO())

    def test_retreat_and_return(self):
        p = self.pilot()
        p.reflexes(state(10, {"shield": 0, "armor": 30}), [])
        p.reflexes(state(12, {"shield": 90, "armor": 30}), [])            # enemy still near: stays away
        self.assertEqual(p.link.orders, ["retreat"])
        p.reflexes(state(60, {"shield": 90, "armor": 30}, 0), [])
        self.assertEqual(p.link.orders, ["retreat", "follow"])
        self.assertFalse(p.fled)

    def test_repairs_first_when_allowed_to_spend(self):
        p = self.pilot()
        p.reflexes(state(10, {"shield": 0, "hull": 50}), [])
        p.reflexes(state(60, {"shield": 90, "hull": 50}, 0, spend=5000), [])
        self.assertEqual(p.link.orders, ["retreat", "repair"])

    def test_swarm_retreats_early(self):
        p = self.pilot()
        p.reflexes(state(10, {"shield": 35}, 1), [])
        self.assertEqual(p.link.orders, [])
        p.reflexes(state(12, {"shield": 35}, 4), [])
        self.assertEqual(p.link.orders, ["retreat"])

    def test_covers_player_then_follows_again(self):
        p = self.pilot()
        p.reflexes(state(10, {}), [{"event": "player_under_fire"}])
        p.reflexes(state(20, {"order": "Protect"}, 0), [])
        self.assertEqual(p.link.orders, ["protect"])
        p.reflexes(state(50, {"order": "Protect"}, 0), [])
        self.assertEqual(p.link.orders, ["protect", "follow"])

    def test_told_to_hold_stays_out(self):
        p = self.pilot()
        p.standing[2] = "hold"
        p.reflexes(state(10, {"order": "Hold position"}), [{"event": "player_under_fire"}])
        self.assertEqual(p.link.orders, [])

    def test_refused_reflex_waits(self):
        p = self.pilot(["retreat"])
        for t in (10, 12, 14, 30):
            p.reflexes(state(t, {"shield": 0, "hull": 20}), [])
        self.assertEqual(p.link.orders, ["retreat", "retreat"])


class Sentences(unittest.TestCase):
    STATUS = {"ships": ["Lancer", "Kestrel"], "enemies": ["RJK Reaper 7"], "stations": ["Rest Outpost"]}

    def parts(self, text):
        said = []
        found = understand(text, self.STATUS, lambda s: said.append(s) or "protect")
        return [f[0] for f in found], said, [f[2] for f in found]

    def test_split(self):
        self.assertEqual(self.parts("RED, Lancer cover me and Kestrel stay")[:2], (["Lancer", "Kestrel"], ["cover me", "stay"]))
        self.assertEqual(self.parts("come here, Lancer")[:2], (["Lancer"], ["come here"]))
        self.assertEqual(self.parts("Lancer, guard Kestrel"), (["Lancer"], ["guard Kestrel"], ["Kestrel"]))

    def test_button(self):
        found = understand("Repair and rearm", self.STATUS, None)
        self.assertEqual([f[1] for f in found], ["repair", "rearm"])


if __name__ == "__main__":
    unittest.main()

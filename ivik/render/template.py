"""Deterministic template renderer."""

from ivik.world import index, state_at

from .base import Renderer


def _join(names):
    names = list(names)
    if not names:
        return "none"
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " and " + names[-1]


def _article(word):
    return "an" if word[0].lower() in "aeiou" else "a"


class TemplateRenderer(Renderer):
    """Renders the initial world (Year 0) plus one document per event."""

    name = "template"

    def render(self, world):
        initial = state_at(world, 0)
        ids = index(initial)

        def n(entity_id):
            return ids[entity_id]["name"]

        docs = {}
        for system in initial["systems"]:
            planets = [p["name"] for p in initial["planets"]
                       if p["system"] == system["id"]]
            body = [
                "%s is a star system orbiting %s %s." % (
                    system["name"], _article(system["star"]), system["star"]),
                "The star of the %s system is %s %s." % (
                    system["name"], _article(system["star"]), system["star"]),
                "The planets of the %s system are %s." % (system["name"], _join(planets)),
            ]
            docs[system["id"] + ".md"] = self._doc(
                "%s system" % system["name"], 0, body)

        for planet in initial["planets"]:
            settlements = [s["name"] for s in initial["settlements"]
                           if s["planet"] == planet["id"]]
            body = [
                "%s is %s %s planet in the %s system." % (
                    planet["name"], _article(planet["climate"]), planet["climate"],
                    n(planet["system"])),
                "The planet %s orbits within the %s system." % (
                    planet["name"], n(planet["system"])),
                "The climate of %s is %s." % (planet["name"], planet["climate"]),
                "Settlements on %s: %s." % (planet["name"], _join(settlements)),
                "%s is controlled by the %s." % (planet["name"], n(planet["controlled_by"])),
            ]
            docs[planet["id"] + ".md"] = self._doc(planet["name"], 0, body)

        for settlement in initial["settlements"]:
            planet = ids[settlement["planet"]]
            residents = [c["name"] for c in initial["characters"]
                         if c["residence"] == settlement["id"]]
            body = [
                "%s is %s %s on the planet %s in the %s system." % (
                    settlement["name"], _article(settlement["kind"]), settlement["kind"],
                    planet["name"], n(planet["system"])),
                "%s is located on %s." % (settlement["name"], planet["name"]),
                "%s is controlled by the %s." % (
                    settlement["name"], n(settlement["controlled_by"])),
                "Residents of %s: %s." % (settlement["name"], _join(residents)),
            ]
            docs[settlement["id"] + ".md"] = self._doc(settlement["name"], 0, body)

        leaders = {f["leader"]: f for f in initial["factions"]}
        for character in initial["characters"]:
            home = ids[character["residence"]]
            planet = ids[home["planet"]]
            body = [
                "%s is %s %s." % (character["name"], _article(character["occupation"]),
                                  character["occupation"]),
                "%s is a member of the %s." % (character["name"], n(character["faction"])),
                "%s lives in %s on the planet %s." % (
                    character["name"], home["name"], planet["name"]),
            ]
            if character["id"] in leaders:
                body.append("%s is the leader of the %s." % (
                    character["name"], leaders[character["id"]]["name"]))
            docs[character["id"] + ".md"] = self._doc(character["name"], 0, body)

        for faction in initial["factions"]:
            members = [c["name"] for c in initial["characters"]
                       if c["faction"] == faction["id"]]
            controlled = [s["name"] for s in initial["settlements"]
                          if s["controlled_by"] == faction["id"]]
            body = [
                "The %s is a faction." % faction["name"],
                "The %s is led by %s." % (faction["name"], n(faction["leader"])),
                "The leader of the %s is %s." % (faction["name"], n(faction["leader"])),
                "Members of the %s: %s." % (faction["name"], _join(members)),
                "Settlements controlled by the %s: %s." % (faction["name"], _join(controlled)),
            ]
            docs[faction["id"] + ".md"] = self._doc(faction["name"], 0, body)

        full = index(world)
        for event in world["events"]:
            year = event["year"]
            if event["type"] == "leader_change":
                faction = full[event["faction"]]["name"]
                old, new = full[event["old_leader"]]["name"], full[event["new_leader"]]["name"]
                title = "Leadership change in the %s" % faction
                body = [
                    "In year %d, %s replaced %s as leader of the %s." % (year, new, old, faction),
                    "From year %d, the %s is led by %s." % (year, faction, new),
                    "%s is no longer the leader of the %s." % (old, faction),
                ]
            elif event["type"] == "relocation":
                who = full[event["character"]]["name"]
                old = full[event["from_settlement"]]
                new = full[event["to_settlement"]]
                title = "Relocation of %s" % who
                body = [
                    "In year %d, %s moved from %s to %s." % (year, who, old["name"], new["name"]),
                    "From year %d, %s lives in %s on the planet %s." % (
                        year, who, new["name"], full[new["planet"]]["name"]),
                    "%s no longer lives in %s." % (who, old["name"]),
                ]
            else:
                settlement = full[event["settlement"]]["name"]
                old = full[event["from_faction"]]["name"]
                new = full[event["to_faction"]]["name"]
                title = "Change of control over %s" % settlement
                body = [
                    "In year %d, control of %s passed from the %s to the %s." % (
                        year, settlement, old, new),
                    "From year %d, %s is controlled by the %s." % (year, settlement, new),
                    "The %s no longer controls %s." % (old, settlement),
                ]
            docs[event["id"] + ".md"] = self._doc(title, year, body)
        return docs

    @staticmethod
    def _doc(title, year, sentences):
        return "# %s\nYear: %d\n\n%s\n" % (title, year, "\n".join(sentences))

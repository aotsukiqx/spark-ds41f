#!/usr/bin/env python3
"""Write the prompt set of the c1 tool-call proxy (c1-tool-proxy/prompts.jsonl): 64 prompts, each a
file of about 520 words with exactly six misspelled words, and an instruction to answer with one
JSON tool call (apply_edit) whose new_text argument carries the whole corrected file.

usage: experiments/2026-12-16-copy31-image/scripts/make_c1_tool_prompts.py [OUT.jsonl]

Deterministic: the file list, every line and every typo come from seeds derived from the prompt
index, so re-running writes the same bytes (the suite records the set's digest). Sonar's `run`
reads the set through `--prompts PATH` ({"id", "text"} objects). The output is text (a JSON object
in the message content), not an OpenAI tool_calls delta: Sonar's stream accounting counts a chunk
as output only when it carries text or token ids, which was not verified for tool_calls deltas, so
the requests carry no `tools` and the model writes the call as text.

This is a proxy for the upstream record's `c1_edit` column (experiments/2026-12-04-concave-copy31-
marginal-tau/README.md at 0e9623b89: stock-1126 256.6, 2-Boot Mean +34.4%), whose prompt definition
is not in any tree. It is not that workload and its tok/s are not comparable with those numbers.
"""
import sys
from pathlib import Path

WORDS = ("time year people way day man thing woman life child world school state family student group "
         "country problem hand part place case week company system program question work government "
         "number night point home water room mother area money story fact month lot right study book "
         "eye job word business issue side kind head house service friend father power hour game line "
         "end member law car city community name president team minute idea body information back "
         "parent face others level office door health person art war history party result change "
         "morning reason research girl guy moment air teacher force education foot boy age policy "
         "process music market sense nation plan college interest death experience effect use class "
         "control care field development role effort rate heart drug show leader light voice wife "
         "police mind price report decision son view relationship town road arm difference value "
         "building action model season society tax director position player record paper space ground "
         "event official matter center couple site project activity star table need court oil "
         "situation cost industry figure street image phone data picture practice piece land product "
         "doctor wall patient worker news test movie north love support technology step baby computer "
         "type attention film tree source truth performance radio recognition board oven").split()
TYPOS = {"the": "teh", "and": "adn", "with": "wtih", "from": "form", "that": "taht", "for": "fro"}
FILLERS = ("the", "of", "and", "a", "to", "in", "is", "that", "for", "with", "was", "on", "are", "as",
           "from", "at", "be", "by", "this", "had", "not", "are", "but", "for", "or", "an", "if")


class Random:
    """A small deterministic generator (so the set does not depend on Python's Mersenne Twister)."""

    def __init__(self, seed: int):
        self.state = (seed * 6364136223846793005 + 1442695040888963407) % (1 << 64)

    def below(self, n: int) -> int:
        self.state = (self.state * 6364136223846793005 + 1442695040888963407) % (1 << 64)
        return (self.state >> 33) % n


def document(index: int) -> tuple[str, list[tuple[str, str]]]:
    """The file's text (24 numbered lines) and its six (correct, misspelled) word pairs."""
    rng = Random(1_000_003 * (index + 1))
    lines, typos = [], []
    slots: list[int] = []
    while len(slots) < 6:
        slot = rng.below(24 * 8)
        if slot not in slots:
            slots.append(slot)
    slots.sort()
    for number in range(24):
        words = []
        for position in range(8):
            filler = FILLERS[rng.below(len(FILLERS))]
            content = WORDS[rng.below(len(WORDS))]
            words.append(filler)
            words.append(content)
            if len(typos) < len(slots) and number * 8 + position == slots[len(typos)]:
                # Replace the line's first filler word by one of the six typo sources, then misspell it.
                source = list(TYPOS)[len(typos)]
                words[0] = source
                typos.append((source, TYPOS[source]))
        lines.append(f"Line {number + 1}: " + " ".join(words) + ".")
    text = "\n".join(lines)
    for correct, wrong in typos:
        text = text.replace(f" {correct} ", f" {wrong} ", 1)
    return text, typos


def main(argv: list[str]) -> int:
    out = Path(argv[1] if len(argv) > 1 else Path(__file__).resolve().parents[1] / "c1-tool-proxy" / "prompts.jsonl")
    rows = []
    for index in range(64):
        text, typos = document(index)
        path = f"notes/t{index:03d}.txt"
        instruction = (
            "You are a file-editing agent with one tool, apply_edit(path: string, new_text: string). "
            f"Below is the text of the file {path}. It contains exactly six misspelled words. "
            "Call apply_edit to fix them: reply with one JSON object and nothing else, of the form "
            '{"tool": "apply_edit", "arguments": {"path": "<path>", "new_text": "<the complete corrected file>"}}. '
            "new_text is the whole file with the six misspelled words corrected and nothing else changed; "
            "keep every line and the line numbers.\n\n"
            f"----- FILE {path} -----\n{text}")
        assert len(typos) == 6 and len({wrong for _, wrong in typos}) == 6 and all(f" {wrong} " in text for _, wrong in typos)
        rows.append({"id": f"t{index:03d}", "text": instruction})
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(__import__("json").dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    print(f"{out}: {len(rows)} prompts")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

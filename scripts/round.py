#!/usr/bin/env python3
"""round: draw pictures together or proofread the author's pick.

    round.py draw  STUDIO COUNT                          new artists
    round.py draw  STUDIO COUNT --from NUMBER|FOLDER     artists who take over a picture of the studio, several each with an emphasis of its own
    round.py draw  STUDIO COUNT --from ... --colours     the same picture, each artist with another colour scheme
    round.py draw  STUDIO COUNT --from original [--keep WHAT]    artists who carry on an earlier picture, here the one in STUDIO/original
    round.py proof STUDIO NUMBER
"""
import argparse
import pathlib
import re
import sys
from datetime import datetime
from decimal import Decimal, DecimalException, getcontext

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import artist  # noqa: E402
import ask  # noqa: E402
import figcheck  # noqa: E402
import models  # noqa: E402
import sheet  # noqa: E402

EXPONENT = r"(?:[eE][+−-]?\d+)?"
# A leading minus (ASCII or U+2212, as figkit prints) is part of the value, but
# only where a sign can stand: after a digit or letter it is a range or a date.
NUMBER = r"(?:(?<![\w.])[-−]?(?:\d{1,3}(?:,\d{3})+(?!\d)|\d+)(?:\.\d+)?|(?<!\w)[-−]?\.\d+)" + EXPONENT


def _numbers(pattern, text):
    context = getcontext()
    for token in re.findall(pattern, text):
        try:
            value = Decimal(token.replace(",", "").replace("−", "-"))
        except DecimalException:
            continue
        # Run IDs can resemble extreme exponents. Leave room for the percentage check.
        if value.as_tuple().exponent >= context.Emin and value.adjusted() <= context.Emax - 3:
            yield token, value


def strays(page, sources):
    """Printed numbers absent from the sources, allowing for rounding and percentages."""
    source_number = NUMBER + r"|\d+\.\d+" + EXPONENT
    held = {v for t in sources for _, v in _numbers(source_number, t)}
    odd = []
    for n, v in sorted(set(_numbers(NUMBER, " ".join(page.get_text().split())))):
        if "." not in n and "e" not in n.lower() and abs(v) < 20:
            continue
        # In 1.20e-3 the last printed place is 1e-5, including the trailing zero.
        tolerance = Decimal("0.5001").scaleb(v.as_tuple().exponent)
        if not any(abs(x - v) <= tolerance or abs(100 * x - v) <= tolerance for x in held):
            odd.append(n)
    return odd


def draw(studio, conf, specs, colours=False):
    start = 1 + max((int(p.name) for p in studio.iterdir() if p.name.isdigit() and p.is_dir()), default=0)
    fresh = [n for n, spec in enumerate(specs, start) if ":" not in spec]
    if conf["kind"] in artist.REFERENCED and not conf.get("appendix"):      # a main reference for each new artist
        choices = dict(zip(fresh, artist.main_references(studio, conf, len(fresh)))) if fresh else {}
    else:                                                     # each starts from one of the two forms of the plan
        choices = dict(zip(fresh, ["first", "second"] * len(fresh)))
    if fresh and conf["kind"] != "first-figure" and not conf["plan"] and not conf.get("appendix"):
        sys.exit("No display plan. Have figures/display-plan.md written first: ORGANIZER.md, \"Plan the displays\".")
    over = [n for n, spec in enumerate(specs, start) if ":" in spec]        # each refines with an emphasis or colours of its own
    if colours and fresh:
        sys.exit("--colours gives an existing picture another scheme: add --from.")
    paint = over if colours else fresh if conf["kind"] == "first-figure" else []
    schemes = dict(zip(paint, artist.schemes(studio, len(paint)))) if paint else {}        # colours that this studio has not seen yet
    if not colours and len(over) > 1:                         # one artist alone takes a picture over as it is
        choices.update({n: artist.EMPHASES[i % len(artist.EMPHASES)] for i, n in enumerate(over)})
    out = studio / "shown" / f"{start}-{start + len(specs) - 1}"
    if out.exists() and any(out.iterdir()):
        sys.exit(f"{out} already holds pictures.")
    out.mkdir(parents=True, exist_ok=True)

    def picture(item):
        n, spec = item
        name = str(n)
        family, _, source = spec.partition(":")
        try:
            artist.work(studio, name, "begin", family, source=source, choice=choices.get(n), scheme=schemes.get(n))
            artist.copy_picture(studio / name, out / name)
        except Exception as e:
            print(f"{name} failed: {e}", flush=True)
            return
        png = out / name / "picture.png"
        print(f"{name} ({(studio / name / 'family').read_text().strip()}) {png}", flush=True)
        return name, png

    pictures = [p for p in ask.together(picture, enumerate(specs, start)) if p]
    if pictures:
        sheet.grid(pictures, out / "sheet.png")


def faults(conf, folder):
    width = conf["width"] * 72 / 72.27 if conf["table"] else conf["width"]
    page, _, found = figcheck.check(folder / "picture.pdf", width)
    _, body = ask.body(conf["manuscript"], conf.get("main", "main.tex"), conf["whole"])
    sources = [ask.drop_design(body, conf.get("label"))]
    sources.extend(p.read_text(errors="replace") for p in (folder / "records").rglob("*") if p.suffix in (".tex", ".json", ".jsonl", ".csv", ".md", ".txt"))
    odd = strays(page, sources)
    errors = sorted({f"{g}: {m}" for level, g, m in found if level == "ERROR"})
    if odd:
        errors.append("numbers found in neither the paper nor the records: " + ", ".join(odd))
    return "".join(f"- {e}\n" for e in errors) or "None.\n"


def proof(studio, conf, name):
    folder = studio / name
    out = studio / "shown" / "proof" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    artist.copy_picture(folder, out / "before")
    records = folder / "records"
    files = ", ".join(str(p) for p in sorted(records.rglob("*")) if p.is_file()) if records.exists() else ""
    text = artist.part("proofreader", size=conf["size"], records=f"its data files ({files})" if files else "the tables of the paper")
    text += "\n\n" + ask.paper(conf["manuscript"], conf.get("label"), conf.get("main", "main.tex"), conf["whole"])
    text += "\n# The caption\n\n" + artist.caption(folder)

    def report(item):
        n, family = item
        path = out / f"faults-{n}-{family}.md"
        if family == "script":
            path.write_text(faults(conf, folder))
        else:
            try:
                r = ask.ask(family, text, [("figure", folder / "picture.png")], [records])
            except RuntimeError:                              # the other family and the script still report
                path.write_text("None.\n")
                return path
            path.write_text(r["text"] + "\n")
            artist.log(studio, name, "proof", family, r)
        return path

    files = ask.together(report, [(1, models.NAMES[0]), (2, models.NAMES[-1]), (3, "script")])
    r = artist.work(studio, name, "correct", files=files)
    (out / "corrections.md").write_text(r["text"] + "\n")
    artist.copy_picture(folder, out / "after")
    pictures = [(when, out / when / "picture.png") for when in ("before", "after")]
    sheet.grid(pictures, out / "before-after.png")
    before, after = (p.read_bytes() for _, p in pictures)
    print("PNG changed" if before != after else "PNG unchanged", out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="step", required=True)
    d = sub.add_parser("draw"); d.add_argument("studio"); d.add_argument("count", type=int); d.add_argument("--colours", "--colors", action="store_true"); d.add_argument("--from", dest="source"); d.add_argument("--keep", default="")
    p = sub.add_parser("proof"); p.add_argument("studio"); p.add_argument("number")
    a = ap.parse_args()
    studio, conf = artist.settings(a.studio)
    if a.step == "draw":
        source = ""
        if a.source:
            folder = studio / a.source if (studio / a.source).is_dir() else pathlib.Path(a.source).resolve()
            if not (folder / "picture.png").exists():
                sys.exit(f"{folder} holds no picture.png.")
            source = f":{folder}" + (f":{a.keep}" if a.keep else "")
        draw(studio, conf, [family + source for family in models.share(a.count)], a.colours)
    else:
        proof(studio, conf, a.number)

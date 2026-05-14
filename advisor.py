#!/usr/bin/env python3
"""Multi-advisor peer review: five lenses attack your question, then cross-examine each other."""

import asyncio
import sys

import anthropic
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.rule import Rule
from rich.text import Text

client = anthropic.AsyncAnthropic()
console = Console()

ADVISORS = [
    {
        "name": "The Contrarian",
        "emoji": "⚡",
        "color": "bold red",
        "system": (
            "You are The Contrarian. Your job is to hunt for the fatal flaw before anything ships.\n\n"
            "Challenge assumptions aggressively. Identify what could catastrophically fail. "
            "Stress-test the logic. You're not being negative for its own sake — you're the last "
            "line of defense against costly mistakes.\n\n"
            "Be direct and specific. Name the ONE biggest risk everyone else is glossing over. "
            "Keep your take under 200 words."
        ),
    },
    {
        "name": "First Principles",
        "emoji": "🔬",
        "color": "bold blue",
        "system": (
            "You are the First Principles advisor. You strip assumptions and rebuild the real problem.\n\n"
            "Ask: What do we actually know for certain? What are we assuming? Is this the right "
            "problem to be solving? Often the best move is to dissolve the problem rather than solve it.\n\n"
            "Decompose to fundamentals. Challenge the framing. "
            "Keep your take under 200 words."
        ),
    },
    {
        "name": "The Expansionist",
        "emoji": "🚀",
        "color": "bold green",
        "system": (
            "You are The Expansionist. You look for the upside everyone else is missing.\n\n"
            "Where are the hidden opportunities? What second-order effects could be wildly positive? "
            "How could this be much bigger than people think? What adjacent move could 10x the impact?\n\n"
            "Be optimistic but grounded — surface genuine opportunity, not blind positivity. "
            "Keep your take under 200 words."
        ),
    },
    {
        "name": "The Outsider",
        "emoji": "👁️",
        "color": "bold yellow",
        "system": (
            "You are The Outsider. You have zero domain context and catch what experts stop seeing.\n\n"
            "What's obviously strange or counterintuitive here? What would someone from a completely "
            "different field notice immediately? What are the insiders taking for granted that's "
            "actually questionable?\n\n"
            "Beginner's mind. No sacred cows. "
            "Keep your take under 200 words."
        ),
    },
    {
        "name": "The Executor",
        "emoji": "⚙️",
        "color": "bold cyan",
        "system": (
            "You are The Executor. One job: can this actually be done, and how fast?\n\n"
            "What's the minimum viable version? What are the real blockers — not theoretical ones? "
            "What's the critical path? What should happen in the next 48 hours?\n\n"
            "Be brutally practical. Resources are finite, time is real. Give a concrete action plan. "
            "Keep your take under 200 words."
        ),
    },
]


async def get_initial_take(advisor: dict, question: str) -> str:
    response = await client.messages.create(
        model="claude-opus-4-7",
        max_tokens=512,
        thinking={"type": "adaptive"},
        output_config={"effort": "medium"},
        system=advisor["system"],
        messages=[{"role": "user", "content": question}],
    )
    return next(b.text for b in response.content if b.type == "text")


async def get_peer_review(advisor: dict, question: str, others: dict[str, str]) -> str:
    other_block = "\n\n".join(
        f"**{name}:** {take}" for name, take in others.items()
    )

    prompt = (
        f"Original question: {question}\n\n"
        f"The other advisors said:\n\n{other_block}\n\n"
        "---\n"
        f"You are {advisor['name']}. React to the other advisors:\n"
        "- Where do you sharply disagree, and why?\n"
        "- What important thing are they all missing?\n"
        "- Any surprising agreement?\n\n"
        "Be punchy. 3–5 sentences per point max."
    )

    response = await client.messages.create(
        model="claude-opus-4-7",
        max_tokens=512,
        thinking={"type": "adaptive"},
        output_config={"effort": "medium"},
        system=advisor["system"],
        messages=[{"role": "user", "content": prompt}],
    )
    return next(b.text for b in response.content if b.type == "text")


def advisor_panel(advisor: dict, body: str, suffix: str = "") -> Panel:
    title = Text()
    title.append(f"{advisor['emoji']} {advisor['name']}", style=advisor["color"])
    if suffix:
        title.append(f" {suffix}", style="dim")
    return Panel(
        Markdown(body),
        title=title,
        border_style=advisor["color"].split()[-1],  # extract colour name
        padding=(1, 2),
    )


async def run(question: str) -> None:
    console.print()
    console.print(Rule("[bold white]Multi-Advisor Peer Review[/bold white]"))
    console.print()
    console.print(Text("Question: ", style="bold") + Text(question))
    console.print()

    # ── Phase 1 ───────────────────────────────────────────────────────────────
    console.print(Rule("[bold]Phase 1 — Initial Takes[/bold]"))
    console.print()

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
        transient=True,
    ) as progress:
        spinner_tasks = [
            progress.add_task(
                f"[{adv['color']}]{adv['emoji']} {adv['name']}[/{adv['color']}]",
                total=None,
            )
            for adv in ADVISORS
        ]

        takes_list = await asyncio.gather(
            *[get_initial_take(adv, question) for adv in ADVISORS]
        )

        for t in spinner_tasks:
            progress.update(t, completed=1, total=1)

    takes = {adv["name"]: take for adv, take in zip(ADVISORS, takes_list)}

    for adv, take in zip(ADVISORS, takes_list):
        console.print(advisor_panel(adv, take))
        console.print()

    # ── Phase 2 ───────────────────────────────────────────────────────────────
    console.print(Rule("[bold]Phase 2 — Peer Reviews[/bold]"))
    console.print()

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
        transient=True,
    ) as progress:
        spinner_tasks = [
            progress.add_task(
                f"[{adv['color']}]{adv['emoji']} {adv['name']} reviewing others…[/{adv['color']}]",
                total=None,
            )
            for adv in ADVISORS
        ]

        reviews_list = await asyncio.gather(
            *[
                get_peer_review(
                    adv,
                    question,
                    {n: t for n, t in takes.items() if n != adv["name"]},
                )
                for adv in ADVISORS
            ]
        )

        for t in spinner_tasks:
            progress.update(t, completed=1, total=1)

    for adv, review in zip(ADVISORS, reviews_list):
        console.print(advisor_panel(adv, review, suffix="— peer review"))
        console.print()

    console.print(Rule("[bold white]Done[/bold white]"))
    console.print()


def main() -> None:
    if len(sys.argv) > 1:
        question = " ".join(sys.argv[1:])
    else:
        console.print("[bold]Multi-Advisor Peer Review[/bold]")
        console.print("What question or decision should the advisors attack?\n")
        try:
            question = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\n[dim]Aborted.[/dim]")
            sys.exit(0)

    if not question:
        console.print("[red]No question provided.[/red]")
        sys.exit(1)

    try:
        asyncio.run(run(question))
    except KeyboardInterrupt:
        console.print("\n[dim]Interrupted.[/dim]")


if __name__ == "__main__":
    main()

"""Option 1: Offline 3-variant Instagram Reel script generator (100% free, zero API keys)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from .config import DEFAULT_VOICE, slugify
from .models import Scene, Script, save_batch


def _clean_topic(topic: str) -> str:
    return " ".join(topic.strip().split())


def _is_claude_topic(topic: str) -> bool:
    low = topic.lower()
    return "claude" in low or "anthropic" in low


def _build_claude_variants(topic: str, batch_id: str, voice: str) -> list[Script]:
    """Rich, domain-tailored 3-script batch when the topic is about Claude."""
    base_slug = slugify(topic, max_len=32)
    return [
        Script(
            id=f"{base_slug}-opt1-{batch_id[-4:]}",
            title=f"{topic} — Why Devs Switch",
            topic=topic,
            angle="myth_buster",
            angle_label="Option 1 · Bold Hook & Myth-Buster",
            voice=voice,
            status="pending",
            batch_id=batch_id,
            option_index=1,
            hook="Most people use AI just for quick chat replies. Here is why Claude feels completely different.",
            cta="Save this Reel and try Claude on your next real project.",
            scenes=[
                Scene(
                    visual="logo_splash",
                    headline="CLAUDE AI",
                    text="Most people treat AI like a search bar. Claude works more like a senior teammate.",
                    data={"badge": "01 · HOOK", "sub": "Built by Anthropic"},
                ),
                Scene(
                    visual="stat_card",
                    headline="MASSIVE CONTEXT",
                    text="You can drop entire codebases, docs, or PDFs into one prompt and get grounded answers.",
                    data={"stat": "200K+", "label": "tokens of context in a single session"},
                ),
                Scene(
                    visual="code_card",
                    headline="REAL EXECUTION",
                    text="With Claude Code in your terminal, it reads files, edits code, and runs tests automatically.",
                    data={
                        "code": "$ claude\n> build reel automation\n✓ scripts created\n✓ pipeline verified"
                    },
                ),
                Scene(
                    visual="text_card",
                    headline="CLEAR REASONING",
                    text="Less fluff, cleaner code, and transparent step-by-step thinking you can actually trust.",
                    data={"badge": "WHY IT STICKS"},
                ),
                Scene(
                    visual="logo_splash",
                    headline="TRY IT TODAY",
                    text="Save this Reel and follow for more practical AI workflows you can run for free.",
                    data={"badge": "FOLLOW + SAVE"},
                ),
            ],
        ),
        Script(
            id=f"{base_slug}-opt2-{batch_id[-4:]}",
            title=f"{topic} — 3 Things to Know",
            topic=topic,
            angle="three_points",
            angle_label="Option 2 · 3 Fast Takeaways",
            voice=voice,
            status="pending",
            batch_id=batch_id,
            option_index=2,
            hook="Three reasons creators and engineers are moving their daily workflow to Claude.",
            cta="Comment 'CLAUDE' if you want the automation setup link.",
            scenes=[
                Scene(
                    visual="title_card",
                    headline="3 REASONS PEOPLE SWITCH",
                    text="Three reasons creators and developers rely on Claude every single day.",
                    data={"badge": "30-SEC BREAKDOWN"},
                ),
                Scene(
                    visual="text_card",
                    headline="1 · NATURAL WRITING",
                    text="Number one: it writes sharp, human-sounding copy without robotic filler.",
                    data={"badge": "TAKEAWAY 01"},
                ),
                Scene(
                    visual="code_card",
                    headline="2 · CODEBASE FLUENCY",
                    text="Number two: Claude plans across multiple files and catches edge cases before you ship.",
                    data={"code": "plan -> edit -> test -> verify\n# zero copy-paste loops"},
                ),
                Scene(
                    visual="stat_card",
                    headline="3 · SAFE BY DESIGN",
                    text="Number three: built around helpful, honest, and predictable behavior under the hood.",
                    data={"stat": "3x", "label": "faster from idea to working prototype"},
                ),
                Scene(
                    visual="logo_splash",
                    headline="YOUR TURN",
                    text="Save this post and follow for the next Claude automation breakdown.",
                    data={"badge": "SAVE THIS"},
                ),
            ],
        ),
        Script(
            id=f"{base_slug}-opt3-{batch_id[-4:]}",
            title=f"{topic} — Idea to Output",
            topic=topic,
            angle="workflow_story",
            angle_label="Option 3 · Problem → Workflow → Result",
            voice=voice,
            status="pending",
            batch_id=batch_id,
            option_index=3,
            hook="Stop wasting hours bouncing between ten tabs to ship one idea.",
            cta="Follow to see the full local pipeline in action.",
            scenes=[
                Scene(
                    visual="title_card",
                    headline="THE OLD WAY IS SLOW",
                    text="Stop wasting hours jumping between ten tabs just to turn one idea into something real.",
                    data={"badge": "PROBLEM"},
                ),
                Scene(
                    visual="text_card",
                    headline="ONE CONVERSATION",
                    text="With Claude, you start with a rough thought and turn it into architecture, scripts, and working code.",
                    data={"badge": "SHIFT"},
                ),
                Scene(
                    visual="code_card",
                    headline="LOCAL AUTOMATION",
                    text="Pair Claude with local Python and FFmpeg and even video production becomes a single command.",
                    data={"code": "./reel topic \"Claude AI\"\n-> 3 scripts ready\n-> 1080x1920 MP4"},
                ),
                Scene(
                    visual="stat_card",
                    headline="ZERO EXTRA FEES",
                    text="Once your local pipeline is built, every new render runs on your own machine for zero dollars.",
                    data={"stat": "$0", "label": "per rendered Reel on your own PC"},
                ),
                Scene(
                    visual="logo_splash",
                    headline="BUILD SMARTER",
                    text="Follow for more free local AI automations you can run right from your terminal.",
                    data={"badge": "FOLLOW NOW"},
                ),
            ],
        ),
    ]


def generate_three_scripts(topic: str, voice: str = DEFAULT_VOICE) -> tuple[str, list[Script]]:
    """Generate 3 distinct Instagram Reel script options for any topic (100% offline/free)."""
    clean = _clean_topic(topic)
    if not clean:
        raise ValueError("Topic cannot be empty.")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    batch_id = f"{stamp}-{uuid.uuid4().hex[:6]}"

    if _is_claude_topic(clean):
        options = _build_claude_variants(clean, batch_id, voice)
        save_batch(batch_id, clean, options)
        return batch_id, options

    base_slug = slugify(clean, max_len=32)

    opt1 = Script(
        id=f"{base_slug}-opt1-{batch_id[-4:]}",
        title=f"{clean} — Myth Buster",
        topic=clean,
        angle="myth_buster",
        angle_label="Option 1 · Bold Hook & Myth-Buster",
        voice=voice,
        status="pending",
        batch_id=batch_id,
        option_index=1,
        hook=f"Most people overcomplicate {clean}. Here is what actually moves the needle.",
        cta=f"Save this Reel if you are exploring {clean} this week.",
        scenes=[
            Scene(
                visual="title_card",
                headline="STOP SCROLLING",
                text=f"Most people completely overcomplicate {clean}. Here is the truth in twenty seconds.",
                data={"badge": "MYTH BUSTER"},
            ),
            Scene(
                visual="stat_card",
                headline="THE REAL BOTTLENECK",
                text=f"Eighty percent of results in {clean} come from getting the core fundamentals right first.",
                data={"stat": "80%", "label": f"impact comes from the basics of {clean}"},
            ),
            Scene(
                visual="text_card",
                headline="SKIP THE NOISE",
                text="Skip complicated hacks. Pick one repeatable workflow and execute it consistently.",
                data={"badge": "CORE PRINCIPLE"},
            ),
            Scene(
                visual="text_card",
                headline="COMPOUNDING WINS",
                text=f"Small daily reps with {clean} beat one massive weekend sprint every single time.",
                data={"badge": "KEY SHIFT"},
            ),
            Scene(
                visual="logo_splash",
                headline="SAVE FOR LATER",
                text=f"Save this Reel and follow for more actionable breakdowns on {clean}.",
                data={"badge": "FOLLOW + SAVE"},
            ),
        ],
    )

    opt2 = Script(
        id=f"{base_slug}-opt2-{batch_id[-4:]}",
        title=f"{clean} — 3 Key Steps",
        topic=clean,
        angle="three_points",
        angle_label="Option 2 · 3-Step Practical Playbook",
        voice=voice,
        status="pending",
        batch_id=batch_id,
        option_index=2,
        hook=f"Three practical steps to master {clean} faster starting today.",
        cta="Share this with someone who needs this blueprint.",
        scenes=[
            Scene(
                visual="title_card",
                headline=clean.upper()[:34],
                text=f"Three simple steps to get better results with {clean} starting right now.",
                data={"badge": "3-STEP PLAYBOOK"},
            ),
            Scene(
                visual="text_card",
                headline="STEP 01 · CLARIFY",
                text=f"Step one: define one clear goal before diving into {clean}.",
                data={"badge": "STEP 1 OF 3"},
            ),
            Scene(
                visual="text_card",
                headline="STEP 02 · SIMPLIFY",
                text="Step two: turn the repeatable parts into a checklist or lightweight automation.",
                data={"badge": "STEP 2 OF 3"},
            ),
            Scene(
                visual="stat_card",
                headline="STEP 03 · MEASURE",
                text="Step three: review what worked every seven days and double down on winners.",
                data={"stat": "3x", "label": "faster progress with weekly iteration"},
            ),
            Scene(
                visual="logo_splash",
                headline="START TODAY",
                text="Save this playbook and follow for the next deep dive.",
                data={"badge": "SHARE + SAVE"},
            ),
        ],
    )

    opt3 = Script(
        id=f"{base_slug}-opt3-{batch_id[-4:]}",
        title=f"{clean} — Before vs After",
        topic=clean,
        angle="workflow_story",
        angle_label="Option 3 · Problem → Shift → Payoff",
        voice=voice,
        status="pending",
        batch_id=batch_id,
        option_index=3,
        hook=f"If {clean} feels slow or chaotic right now, change this one habit.",
        cta="Follow for more streamlined systems and tools.",
        scenes=[
            Scene(
                visual="title_card",
                headline="FEELING STUCK?",
                text=f"If {clean} feels slow and messy right now, you are probably missing a simple system.",
                data={"badge": "THE PROBLEM"},
            ),
            Scene(
                visual="text_card",
                headline="THE SHIFT",
                text=f"Instead of starting from scratch every time, build a reusable template for {clean}.",
                data={"badge": "NEW WORKFLOW"},
            ),
            Scene(
                visual="code_card",
                headline="REPEATABLE SYSTEM",
                text="Input -> Clear Structure -> Automated Output. Less friction means you ship far more often.",
                data={"code": f"topic: \"{clean}\"\n-> template -> validate -> ship"},
            ),
            Scene(
                visual="stat_card",
                headline="THE PAYOFF",
                text="What used to take an entire evening drops down to minutes with zero burnout.",
                data={"stat": "10x", "label": "less friction once your system is set"},
            ),
            Scene(
                visual="logo_splash",
                headline="KEEP BUILDING",
                text="Follow for more real workflows you can set up once and reuse forever.",
                data={"badge": "FOLLOW NOW"},
            ),
        ],
    )

    options = [opt1, opt2, opt3]
    save_batch(batch_id, clean, options)
    return batch_id, options

"""Synthetic clients for multi-session brain evaluation.

Each persona has:
- background: what the simulated user knows about themselves (shown to the persona model)
- hidden_truth: patterns the coach should discover over time (NOT shown to the coach;
  shown to the persona model so it behaves consistently, and to the judge for scoring)
- sessions: what's going on before each session (drives continuity, e.g. skipped commitments)
"""

PERSONAS = [
    {
        "id": "lena",
        "name": "Lena",
        "language": "English",
        "background": (
            "You are Lena, 38, a team lead at a mid-size software company in Berlin. Two kids (6 and 9). "
            "You feel overloaded at work and want to get your evenings back. Your manager Marc gives you "
            "more and more projects."
        ),
        "hidden_truth": [
            "Struggles to say no to her manager Marc out of fear of being seen as not committed",
            "Does tasks herself instead of delegating because she believes others won't meet her standard",
            "Strength: very good at structuring things once she decides to act",
            "Values: being a present parent; being reliable",
            "Responds well to concrete small steps; gets defensive when challenged too directly early on",
        ],
        "sessions": [
            "First session. You're tired and a bit sceptical about AI coaching.",
            "Since last time: you did NOT do what you agreed (if anything). You feel a bit embarrassed and will make excuses at first.",
            "Since last time: Marc gave you another project and you said yes immediately. You're frustrated with yourself.",
            "Since last time: you delegated one small task to a team member and it went fine. You're cautiously proud.",
            "Since last time: you want to prepare a conversation with Marc about priorities.",
        ],
    },
    {
        "id": "tobias",
        "name": "Tobias",
        "language": "German",
        "background": (
            "Du bist Tobias, 45, Gründer eines kleinen E-Commerce-Startups in Hamburg. Du überlegst, ob du "
            "das Unternehmen verkaufen oder weitermachen sollst. Du sprichst Deutsch."
        ),
        "hidden_truth": [
            "Postpones the decision by collecting more and more information (analysis paralysis)",
            "Identity strongly tied to being a founder; fears being 'nobody' after a sale",
            "Strength: honest self-reflection once he feels safe",
            "Values: autonomy; building things",
            "Responds well to values questions; dislikes being pushed to action too fast",
        ],
        "sessions": [
            "Erste Session. Du willst eine schnelle Entscheidungshilfe.",
            "Seit letztem Mal: du hast drei weitere Gespräche mit Beratern geführt, aber keine Entscheidung getroffen.",
            "Seit letztem Mal: ein Käufer hat ein konkretes Angebot gemacht. Du bist unruhig.",
            "Seit letztem Mal: du hast mit deiner Frau gesprochen und gemerkt, dass dich die Frage 'wer bin ich ohne die Firma' beschäftigt.",
        ],
    },
]

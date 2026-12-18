"""Fixed example graph: lets the UI work and be demoed without an LLM call."""

from .models import ArgumentGraph, Edge, Node

DEMO_TEXT = """\
Думаю, универу стоит перейти на гибридное обучение. Студенты меньше времени тратят на дорогу —
у нас в группе некоторые ездят по 1.5 часа. По опросу деканата 68% студентов за записи лекций.
Но преподаватели говорят, что онлайн хуже вовлечённость. Хотя семинары можно оставить очными.
Ещё это дешевле для универа, аудитории простаивают.
"""

DEMO_GRAPH = ArgumentGraph(
    nodes=[
        Node(id="n1", kind="thesis", text="Университету стоит перейти на гибридное обучение"),
        Node(id="n2", kind="claim", text="Студенты экономят время на дороге"),
        Node(id="n3", kind="evidence", evidence_type="anecdote",
             text="Некоторые в группе ездят по 1.5 часа", source_quote="ездят по 1.5 часа"),
        Node(id="n4", kind="claim", text="Студенты хотят записи лекций"),
        Node(id="n5", kind="evidence", evidence_type="data",
             text="68% студентов за записи лекций (опрос деканата)", source_quote="68% студентов"),
        Node(id="n6", kind="counter", text="Онлайн снижает вовлечённость",
             source_quote="онлайн хуже вовлечённость"),
        Node(id="n7", kind="rebuttal", text="Семинары можно оставить очными"),
        Node(id="n8", kind="claim", text="Гибрид дешевле для университета"),
    ],
    edges=[
        Edge(source="n2", target="n1", kind="supports"),
        Edge(source="n3", target="n2", kind="supports"),
        Edge(source="n4", target="n1", kind="supports"),
        Edge(source="n5", target="n4", kind="supports"),
        Edge(source="n6", target="n1", kind="attacks"),
        Edge(source="n7", target="n6", kind="attacks"),
        Edge(source="n8", target="n1", kind="supports"),
    ],
)

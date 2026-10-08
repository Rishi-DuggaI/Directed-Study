"""Hand-made test graphs shared by the IS and VC tests."""


def graph(edge_list, nodes=()):
    g = {v: set() for v in nodes}
    for u, v in edge_list:
        g.setdefault(u, set()).add(v)
        g.setdefault(v, set()).add(u)
    return g


PATH = graph([("a", "b"), ("b", "c"), ("c", "d"), ("d", "e")])          # a-b-c-d-e
STAR = graph([("h", "l1"), ("h", "l2"), ("h", "l3"), ("h", "l4")])      # hub h, leaves l1..l4
TRIANGLE = graph([("x", "y"), ("y", "z"), ("x", "z")])
#   A - B         E - F
#    \ /         / \ /
#     C -- D -- E   G -- H        degrees: A2 B2 C3 D2 E3 F2 G3 H1
EIGHT = graph([("A", "B"), ("A", "C"), ("B", "C"), ("C", "D"), ("D", "E"),
               ("E", "F"), ("E", "G"), ("F", "G"), ("G", "H")])
CAPITAL = {"A": 10, "B": 80, "C": 50, "D": 60, "E": 20, "F": 70, "G": 30, "H": 40}

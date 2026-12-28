from pathlib import Path


def test_full_assembly() -> None:
    path = Path("mechanical/ansys/structural_fea/pod_mount_120kmh_full_assembly.mac")
    lines = [
        s.strip().lower()
        for s in path.read_text("ascii").splitlines()
        if s and not s.startswith("!")
    ]
    stack = []
    for n, line in enumerate(lines):
        assert line.count("(") == line.count(")")
        cmd, *args = line.split(",")
        if cmd == "*if":
            assert args[-1] == "then" and len(args) in (4, 8)
            stack.append("*endif")
        elif cmd == "*do":
            assert len(args) == 3
            stack.append("*enddo")
        elif cmd in ("*endif", "*enddo"):
            assert stack.pop() == cmd
        elif cmd == "*else":
            assert stack[-1] == "*endif"
        elif cmd == "e":
            assert len(args) == 8
        elif cmd == "*vwrite":
            assert lines[n + 1].startswith("(")
    assert not stack

    def values(name: str) -> list[float]:
        return list(
            map(
                float,
                next(s for s in lines if s.startswith(name + "(1)=")).split("=")[1].split(","),
            )
        )

    assert len(values("syld")) == 4
    for y, u in zip(values("syld"), values("sult"), strict=True):
        assert 0 < y <= u
    assert all(f"mp,ex,{i}," in "\n".join(lines) for i in range(1, 6))
    assert lines.count("*do,loadid,1,2") == 2
    assert {
        "vel=120/3.6",
        "f,all,fx,drag/nn",
        "f,all,fz,(lift+vib)/nn",
        "bt=cool*(2-loadid)",
        "bfe,all,temp,1,bt,bt,bt,bt",
        "bfe,all,temp,5,bt,bt,bt,bt",
        "nsel,r,loc,x,pitch,2*pitch",
        "solve",
        "*get,converged,active,0,solu,cnvg",
        "*if,converged,ne,1,then",
        "*return",
        "/graphics,full",
        "esort,etab,vm,0",
        "eusort",
        "set,loadid,last",
        "etable,vm,s,eqv,max",
        "*get,peak,sort,0,max",
        "fos=ys/peak",
        "/show,png",
        "plesol,s,eqv",
        "*cfopen,assembly_fos,csv",
        "*cfclos",
    } <= set(lines)
    assert len(values("freqs")) == len(values("psdval")) == 5

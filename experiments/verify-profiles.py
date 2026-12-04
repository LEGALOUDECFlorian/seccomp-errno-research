import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

baseline = json.loads(
    (ROOT / "profiles/docker-baseline.json").read_text()
)

applications = {
    "cp": ("ioctl", "copy_file_range"),
    "sqlite": ("fchown", "ftruncate"),
}

configurations = {
    "P0": (None, None),
    "P1": (1, None),
    "P2": (None, 1),
    "P3": (1, 1),
    "P4": (38, None),
    "P5": (None, 38),
    "P6": (38, 38),
    "P7": (1, 38),
    "P8": (38, 1),
}


def rules_by_syscall(profile):
    rules = {}

    for rule in profile["syscalls"]:
        for name in rule["names"]:
            details = {
                k: v for k, v in rule.items()
                if k != "names"
            }
            rules.setdefault(name, []).append(details)

    return rules


reference = rules_by_syscall(baseline)
errors = 0

for app, syscalls in applications.items():
    for name, codes in configurations.items():
        path = ROOT / "profiles" / app / f"{name}.json"
        profile = json.loads(path.read_text())

        expected = reference.copy()

        for syscall, code in zip(syscalls, codes):
            if code is not None:
                expected[syscall] = [{
                    "action": "SCMP_ACT_ERRNO",
                    "errnoRet": code,
                }]

        actual = rules_by_syscall(profile)

        same_settings = (
            {k: v for k, v in profile.items() if k != "syscalls"}
            ==
            {k: v for k, v in baseline.items() if k != "syscalls"}
        )

        valid = actual == expected and same_settings

        print(f"{app:8} {name} : {'OK' if valid else 'ERREUR'}")

        if not valid:
            errors += 1

print(f"\nNombre de profils invalides : {errors}")

raise SystemExit(1 if errors else 0)
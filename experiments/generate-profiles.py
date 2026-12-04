import json
from pathlib import Path
from copy import deepcopy

ROOT = Path(__file__).resolve().parent.parent

# Profil Docker de référence
baseline = json.loads(
    (ROOT / "profiles/docker-baseline.json").read_text()
)

# Appels candidats pour chaque application
applications = {
    "cp": ("ioctl", "copy_file_range"),
    "sqlite": ("fchown", "ftruncate"),
}

# Codes d'erreur : EPERM = 1, ENOSYS = 38
# None signifie que l'autorisation reste inchangée.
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


def deny_syscall(profile, syscall, errno):
    # Retirer l'appel des règles existantes
    for rule in profile["syscalls"]:
        if syscall in rule["names"]:
            rule["names"].remove(syscall)

    # Supprimer les groupes devenus vides
    profile["syscalls"] = [
        rule for rule in profile["syscalls"]
        if rule["names"]
    ]

    # Ajouter le refus explicite
    profile["syscalls"].append({
        "names": [syscall],
        "action": "SCMP_ACT_ERRNO",
        "errnoRet": errno,
    })


for app, syscalls in applications.items():
    directory = ROOT / "profiles" / app
    directory.mkdir(parents=True, exist_ok=True)

    for name, errors in configurations.items():
        profile = deepcopy(baseline)

        for syscall, errno in zip(syscalls, errors):
            if errno is not None:
                deny_syscall(profile, syscall, errno)

        destination = directory / f"{name}.json"

        destination.write_text(
            json.dumps(profile, indent=2) + "\n"
        )

        print(f"Profil genere : {destination}")
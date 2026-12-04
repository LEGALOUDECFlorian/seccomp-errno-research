import threading


def worker():
    print("Thread exécuté avec succès")


thread = threading.Thread(target=worker)
thread.start()
thread.join()

print("Programme terminé")
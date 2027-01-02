"""python -m executors <module>…: the executor of those modules (of the platform: audio, calls; of a service: media,
documents; of a GPU service: speech, video, music, conversion), those that its image brings."""
import sys

from .server import main

if __name__ == "__main__":
    main(sys.argv[1:] or ["calls", "audio"])

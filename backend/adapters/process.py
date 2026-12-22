"""Keep console programs such as ffmpeg invisible from the Windows desktop."""
import subprocess

FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)

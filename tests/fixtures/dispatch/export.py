"""Synthetic static review fixture. No executable entry point."""


def check_archive(read):
    try:
        read()
    except OSError:
        return 0
    return 0

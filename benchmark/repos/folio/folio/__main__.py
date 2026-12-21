from .desk import Desk
from .render import render


def main():
    desk = Desk()
    for name, text in [('river', 'Water lilies'), ('field', 'Grass')]:
        job = desk.accept(name, 1, text)
        if job:
            desk.finish(render(job))
    for edition in desk.feed()[0]:
        print(edition.name, edition.text)


if __name__ == '__main__':
    main()

from .model import Edition


def render(job):
    cleaned = ' '.join(job.text.split())
    return Edition(job.name, job.revision, cleaned, len(cleaned.split()))

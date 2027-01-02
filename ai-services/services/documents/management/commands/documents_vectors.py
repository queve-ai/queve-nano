"""The column of the vectors of the documents, for a model of embeddings whose vectors have another length
(DOCUMENTS_EMBEDDING_DIMENSIONS). Those that there are go, because they compare with no question any more: the documents are found by
their words until they are published again, which whoever manages them does and pays.

    manage.py documents_vectors             what would be done
    manage.py documents_vectors --empty     it is done
"""

from django.core.management.base import BaseCommand

from documents import search


class Command(BaseCommand):
    help = "Makes the column of the vectors for the length of DOCUMENTS_EMBEDDING_DIMENSIONS"

    def add_arguments(self, parser):
        parser.add_argument("--empty", action="store_true", help="even if there are vectors: they are removed")

    def handle(self, **options):
        done = search.fit_dimensions(empty=options["empty"])
        if done < 0:
            self.stdout.write(f"{-done} fragments have vectors of {search.dimensions()} numbers. With --empty they are removed: their documents "
                              "are found by their words until they are published again.")
        else:
            self.stdout.write(f"The vectors have {search.dimensions()} numbers. {done} fragments without theirs: publish their documents again.")

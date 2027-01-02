"""The code that the own pieces of queve share, installed in the image of each one
(docs/design/software-architecture.md, 2.6):

- errors      the errors to GlitchTip and the filter of what is sent (docs/design/error-monitoring.md, 4.4);
- env         ${VAR} and ${VAR:-default} in the files that the pieces read at start;
- addresses   the check against SSRF of an address that comes from outside;
- caller      who asks a model that the portal serves, signed with HMAC;
- headers     the headers X-Queve-* between the pieces;
- webhooks    the signature of the events sent by webhook, with HMAC;
- documents   what the conversion of a document shares (the page break of its Markdown);
- objects     the client of the store of objects, over S3 or a folder (docs/design/software-architecture.md, 2.4);
- spool       what is large, in memory up to a size and then in a file without a name; its pieces, as files;
- forms       the fields of a form of any size, by where they are in it;
- peek        what a JSON of any size says at its first level (the usage of an answer);
- jobs        the SDK of the types of job: their hooks, the patterns and the runner of their events
              (docs/design/custom-services.md, 2.4);
- executors   the base of the executors of parts: their context, their errors and their HTTP server
              (docs/design/custom-services.md, 2.5), with httpx;
- contract    whether an answer of a GPU service is as the contract of its API says, with PyYAML and jsonschema.
- marking     the marking of what queve generates with AI: the signed manifest of C2PA, the metadata of each
              format and the marking proxy of a GPU service (docs/design/content-marking.md), with c2pa-python.

Only the standard library (but executors, with httpx, contract and marking): each piece brings what it needs besides.
"""

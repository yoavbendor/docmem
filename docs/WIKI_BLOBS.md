# Trial: Wikipedia passages and images as Lance blob links

docmem keeps a passage's place (`offset`, `length`, `sha256`) in a JSON string and reads the source itself. This trial
puts the place into a Lance **blob.v2 external** column instead: a link (address, position, size) that stores no content
and that nanolance reads. The corpus is the 47 Apollo articles of `examples/apollo_titles.txt`, each at one pinned
revision. The code is `docmem/wikiblob.py`; `tools/wiki_blob_trial.py` runs it all again.

## How a passage can be a link

docmem indexes *cleaned* text, but Wikipedia serves raw wikitext, so the link names the **raw section** the passage is
in. Reading a passage is: fetch the section, check its hash, clean it with the extractor the row names, cut the passage
out, check its hash. An image is simpler: the link is the original file, checked by the SHA-1 Wikipedia publishes.

nanolance fetches the bytes (its web reader is nanos3reader's `HttpRangeSource`), keeps a downloaded page in memory for
the next passage, and waits when the server asks it to. That needs nanolance from 24 December 2026 or later, built where
libcurl's development files are installed; an older build stores the links but refuses to read them.

## Result

| Question | Target | Result |
|---|---|---|
| Do passages come back as indexed? | all | all 1,862, from Wikipedia through nanolance |
| Does vector search find the same? | same as docmem | same first 10, same order, 15 of 15 questions |
| Downloads | one per article | one per page (47 pages, about 20 s for everything) |
| Is article text in the table? | no | no (the 3.1 MB are vectors, links, hashes and headings) |
| Is a changed or deleted source noticed? | always | yes: `changed` or `missing`, never the wrong text (tests) |
| Is the right image in the first 5? | 16 of 20 | **14 of 20: not reached** |

The image table has 997 uses of 902 images in 1.8 MB, and links to 2.9 GB of originals. All but one have a licence.

The six image questions that fail ask for something the caption does not say: "backpack that gave the astronaut air" for
a picture captioned "portable life support system". Adding the file name or leaving out the heading did not help (13 and
14 of 20). The search only sees words; embedding the pictures themselves, or a described version of them, is the next
thing to try. The questions were written from the captions before the first search, not by an independent person.

## Limits

- Images that a template brings along are not found, only those named in the article's own wikitext.
- A section's markup must be complete within the section; if not, the link is the whole page (one short article here).
- When a server asks for a pause longer than a minute, nanolance and docmem wait one minute and ask again. Wikipedia's
  image server asked for ten.
- Only one image was read back from Wikipedia itself (correct, 300 KB): the server then refused the shared address this
  ran from. Reading, changed and missing images are otherwise tested against a local web server.
- The trial has its own two tables. docmem's index, `search` and `ask` do not use them yet.

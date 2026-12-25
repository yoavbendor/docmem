# Wikipedia passages and images as Lance blob links

A Lance **blob.v2 external** column holds a link (address, position, size) and no content. This page describes the links
to Wikipedia: those of the passages, which are in every docmem index, and those of the images, which `docmem scan-wiki
--images` adds. The corpus is the 47 Apollo articles of `examples/apollo_titles.txt`, each at one pinned revision.
`tools/wiki_blob_trial.py` runs it all again.

## Passages

docmem indexes *cleaned* text, but Wikipedia serves raw wikitext and always sends the whole page. So a passage links to
the raw page of its revision, and its `offset` and `length` count bytes in the cleaned text. Reading one is: fetch the
page once, check its hash, clean it with the extractor the row names, cut the passage out, check its hash.

nanolance fetches the bytes (its web reader is nanos3reader's `HttpRangeSource`). If it cannot (it was built without
libcurl, or Wikipedia asks for a pause) docmem downloads the page itself.

| Question | Result |
|---|---|
| Do passages come back as indexed? | all 1,862 |
| Downloads | one per page, about 20 s for all 47; 2 to 4 of them, varying, by docmem's own download instead of the link |
| Does search find what it found before passages had links? | yes: the same 20 passages in the same order, and the same keyword and vector results, for 25 of 25 questions |
| Is article text in the index? | no |
| Is a changed or deleted source noticed? | yes: `changed` or `missing`, never the wrong text (tests) |

## Images

An image's link is the original file, checked by the SHA-1 Wikipedia publishes. The code is `docmem/images.py`. The
table has 1,004 uses of 901 images in 1.9 MB, and links to 2.9 GB of originals. All but one have a licence. Adding them
to an index that already had the articles took 5 seconds and changed nothing about its passages: the same 20 passages
with the same scores for 20 of 20 questions. A search takes about 5 ms once the model is loaded.

The right image is in the first 5 results for **14 of 20** questions; the target was 16. The six that fail ask for
something the caption does not say: "backpack that gave the astronaut air" for a picture captioned "portable life
support system". Adding the file name or leaving out the heading did not help (13 and 14 of 20). The search only sees
words; embedding the pictures themselves, or a described version of them, is the next thing to try. The questions were
written from the captions before the first search, not by an independent person.

## Limits

- Images that a template brings along are not found, only those named in the article's own wikitext.
- When a server asks for a pause longer than a minute, nanolance and docmem wait one minute and ask again. Wikipedia's
  image server asked for ten. `docmem images --save` then gives up on that server and says so.
- Only one image was read back from Wikipedia itself (correct, 300 KB), in each of two runs: the server then refused the shared address this
  ran from. Reading, changed and missing images are otherwise tested against a local web server.

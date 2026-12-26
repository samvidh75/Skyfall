# Wrong clicks, extra requests, false "done"

## Step 1: what differs between the installed version and the new one

The code that checks and carries out a click or typing is the same in both, except for how tables are typed. The installed version has no safer check to copy.

The four "wrong place" runs of the new version (requests 12, 14, 22, 23): in 12 and 14 text was typed into a search box again on top of the old text, or the search was never sent; 23 claimed an answer in the same reply as a press, before seeing the result. The installed version did less on these: on 12 it crashed (`unquote_plus` is not defined), on 23 it did not click at all.

Root fault, in both: typing into a numbered box inserts and never replaces, and what the box holds afterwards is not read.

Evidence: the markers' saved transcripts; the pictures and first records were lost when the temporary folder was cleared.

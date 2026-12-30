# Save the new engine when everything is ready

## Why

`node engine` saved what the node was going to run before it downloaded the image and the model. If a download failed, the previous engine went on, as the command said. But after a stop, or the next day in a node with hours, **what started was the model that had failed**. It was found on a real GPU.

## What Changes

- The new engine is saved when its image and its model are on the machine, and the previous one has ended its answers. If the command fails or is interrupted before, there is nothing to undo.
- If the model cannot be downloaded, the command shows the reason, and not the last lines of a program.
- `node recipes` says how to choose another site if there are no recipes in the known one, and how many it leaves out because they are of other engines or types.
- The guide to delete models works with the new versions of the library of Hugging Face, that keep the files of all the models together: the previous commands showed some kilobytes, and did not free the disk.

## Discarded

- **Saving it at the beginning and going back if it fails**: whoever closes the terminal in the middle leaves it wrong.

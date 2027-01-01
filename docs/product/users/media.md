# Images, sound and video

They are five of the [AI services](ai-services.md): open a project and the tab *AI services*. **You only see the ones for which your platform has a model.**

| Service | What you give | What you get |
|---|---|---|
| [*Image generation*](#images) | A description | PNG |
| [*Speech*](#speech) | A text | MP3, Opus or WAV |
| [*Transcription*](#transcription) | A recording | The text, and its subtitles |
| [*Video generation*](#video) | A description | A clip of some seconds, in MP4 |
| [*Music generation*](#music) | A style and, if you want, lyrics | MP3, Opus or WAV |

Everything that you make is also in [*Jobs*](ai-services.md#what-takes-time-the-jobs), for 7 days.

**The images can be square, wide or tall**: 16:9 is the one of a slide or a video.

**Some of them can wait for hours.** The page says it before you order: the platform does it when it has room. If it has none in 7 days, the job fails, and you can order it again.

## Images

1. Describe what is seen and how it is: the style, the framing, the colours. If it has to have a text, write it between quotation marks, and check it in the image.
2. Choose the size and how many, up to 4.
3. Press *Generate*. They are usually ready in some seconds.

For many images, upload a text file with one description in each line. They are made when there is room, and you download them in a ZIP.

## Speech

Write or paste a text, or upload a `.txt` or `.md` file. Choose the voice, if there are several, and press *Generate*.

A text of up to 1,000 characters is ready in less than a minute. A longer one, up to 200,000, can wait for hours.

If something does not sound right, such as an abbreviation, write it as it is said.

## Transcription

Upload an audio or a video, up to 6 hours and 500 MB. If it is larger, upload only its audio. Say its language, if you know it, and press *Generate when possible*.

You get the text, the subtitles in SRT and VTT, and a JSON file with the times.

The voices of other people are personal data: ask them before.

## Video

Describe the scene: what is seen, how it moves, and how the image is. Each clip is some seconds long, and **it uses a whole GPU for minutes**, so it also spends much more than an image.

If your platform has the models for it, you can add:

- **a narration**, up to 400 characters. If it is longer than the clip, the last image stays until it ends;
- **music** in the background, with the style that you say.

## Music

Describe the style: the genre, the mood, the instruments and the rhythm. Choose the length, from 5 to 120 seconds. If you write lyrics, it is sung. Without them, it is instrumental.

## What you cannot ask for

Before making a video or music, a model reviews what you ask. It rejects sexual, violent or offensive content, and imitating real artists or discrediting real people. Then the job says why, and only the review is paid.

## If you publish it

**Say that it is made with AI.** The images and the speech have no mark that says it. The videos have a text, *Made with AI*: leave it there. In *Speech*, you can start the audio with a spoken notice.

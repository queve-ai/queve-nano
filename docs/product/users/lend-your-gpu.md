# Lend your GPU

If you have a computer with a GPU, you can share it with the other users of the platform, that runs models on it. This page says what you give, what you do, and how
to leave. That computer is then a **node** of the platform, and you are its **owner**.

**The computer has to run Linux.** It does not matter where it is: it connects to the platform by HTTPS, as a browser does, and
**does not open any port**.

## Two ways to lend it

| | You keep the control | You leave it to the platform |
|---|---|---|
| Who chooses and starts the model | You | The administrator of the platform |
| What you run | Your engine, and a container that connects it | One command, once |
| What the platform can do on your computer | Only send requests to your engine | Run programs in containers, with limits |
| Choose it if | You already have an engine, or you do not depend on the same organization | The computer is of the organization, and you do not want to look after it |

Agree on it with the administrator, who sends you the command. **The command has a password**: do not
publish it.

## What you give

In both:

- **The GPU, while a model is loaded.** An engine reserves almost all of its memory, also when nobody is
  asking anything. Your own programs may not fit until you stop it.
- Network, electricity and some memory of the computer.

If you leave it to the platform, also disk: an engine takes from 10 to 50 GB, and a model from 1 to
some tens.

The requests of the users pass through your computer, and you could read them. Treat them as private.

Your computer can be only for your project: ask the administrator for it.

### If you leave it to the platform

Whoever administers the platform can run **any program** on your computer, inside containers. A filter
that also runs there, and that only you can change, rejects:

- seeing your files, your disks, or the network of the computer;
- opening ports;
- seeing or touching your containers;
- containers with privileges.

What the filter does **not** stop:

- **Any of your GPUs can be used.** The administrator chooses which ones, and your computer does not check it.
- **They can download again an image that you have.** A name such as `alpine:latest` can then be another
  version, also for your own containers. If that matters to you, start yours with the digest of the image,
  `name@sha256:...`, that never changes.

**It is a barrier, and not a guarantee.** They can use the GPU, the memory, the disk and the network
without a limit, and a failure in Docker could open the way. Do not accept it on a computer with data
that you cannot lose or show.

## Before you start

> [!IMPORTANT]
> **Your computer has to run Linux**, with an x86_64 or aarch64 processor. This does not work on Windows nor on macOS, and we have not tested it in the Linux of Windows (WSL).

**Check if your computer is ready.** This script says what it already has, what is missing and how to get it. Write the address of your platform at the end:

```bash
curl -fsSLO https://raw.githubusercontent.com/queve-ai/queve-nano/main/check-gpu.sh
sh check-gpu.sh https://ai.example.org
```

It only looks: it does not install nor change anything. To try the GPU inside a container, it downloads a small image, `debian:stable-slim`. When everything is right, send the administrator what it says.

```text
✅ Linux, x86_64
✅ Docker works
✅ Docker Compose 2.40.0
✅ GPU: NVIDIA RTX PRO 4000 Blackwell, 24467 MiB, 580.95.05, 12.0
✅ The containers see the GPU
✅ 500 GB free where Docker keeps its data
✅ It reaches the platform, https://ai.example.org

This computer can be lent.
Send the lines above to the administrator, who tells you the next step.
```

This is what it looks for:

- Linux, on x86_64 or aarch64.
- [Docker](https://docs.docker.com/engine/install/). To leave it to the platform, with Compose 2.23.1 or
  later: `docker compose version` says it.
- With an NVIDIA GPU, the [NVIDIA Container Toolkit][toolkit].
- Permission to use Docker on that computer. The one to lend it, only you can know.
- To leave it to the platform, Docker must only listen on its socket, or ask for a certificate: `ss -ltn` should not show the ports
  2375 or 2376. Through one without a certificate, the filter would be useless.

To keep the control, start your engine too. The [recipes](../administrators/engines.md#on-another-machine)
are the short way: with `ENGINE_BIND=127.0.0.1` only your computer reaches it.

## Join

1. Run the command that the administrator sends you. If you leave it to the platform, before a day
   passes: then it is no longer valid, and you need another one.
2. Tell the administrator, who sees your computer and does the rest.

You do not have to run it again: it connects by itself after a cut or a restart. Nor when the platform
changes the model, the engine or its own version.

You would only need another command to accept something that the filter rejects today, or for a new
version of the filter. Nobody can do that for you.

### Models that you already have

If you leave it to the platform and the models are already in the cache of [Hugging Face](https://huggingface.co), you can lend that
directory, so that they are not downloaded again. The engines only read it, and the platform cannot change nor
delete it. When your computer has already joined, with the name of its node, here `lab-1`:

```bash
label=$(docker inspect --format '{{index .Config.Labels "com.sockguard.owner"}}' queve-nano-agent-lab-1-agent-1)
docker volume create --label "com.sockguard.owner=$label" \
  --opt type=none --opt o=bind,ro --opt device=$HOME/.cache/huggingface/hub models
```

The label says to which platform you lend it. Without it, the filter does not let the platform use it.

- Lend only `hub`: the directory above it can have your token.
- **They could read all that there is in it**, also the models that are private.
- **If the model has symbolic links, what they point to also has to be inside** the directory that you lend. The ones of `hub` are right. If yours are in another place, run this command, that
  has to write nothing. Each line that it writes is a file that the engine will not find:

  ```bash
  docker run --rm -v models:/root/.cache/huggingface/hub:ro alpine \
    find -L /root/.cache/huggingface/hub -type l
  ```

- Tell the administrator the name of the volume, here `models`, and what it has.
- To stop lending it, wait until no engine uses it, and run `docker volume rm models`. Your files stay.

## Day to day

| You want | What to do |
|---|---|
| Use the GPU yourself, or turn off the computer | `./queve-nano-mine`, as below: no answer is cut |
| Do it now, without waiting for the answers | Stop the containers, as below, or turn it off. Some answers are cut, and in some 20 seconds the platform stops counting on you |
| Come back | Nothing, if you used `queve-nano-mine`. If not, start the containers, or turn it on |
| Lend it only at night, or at the weekend | Tell the administrator your hours: ten minutes before the end it receives nothing new, and then its engine stops |
| Know what is running | `docker ps`: everything of the platform starts with `queve-nano-` |

### Your programs go first

Ask the administrator for the script of your computer, and run your programs with it:

```bash
./queve-nano-mine python train.py
```

1. The platform sends nothing new to your computer, and waits for its answers, 10 minutes at most.
2. If you leave it to the platform, its engine stops and the GPU is free. If the engine is yours, run a script that
   stops it, runs your program, and starts it again.
3. Your program runs, with your files, and the platform does not know anything about it.
4. When it ends, also with `Ctrl+C`, the platform uses the computer again, and loads its model.

For more than one program, `./queve-nano-mine bash` opens a terminal, and the computer is yours until you leave
it with `exit`. To turn it off, `./queve-nano-mine sh -c 'sudo poweroff; sleep 300'`. If it is turned off, or the
script is killed, while the computer is yours, it goes on being yours: `./queve-nano-mine true` gives it back.

The script has the password of your computer in the platform: do not share it. With it, anybody could only
stop and start your part.

If you also ask questions to the platform, the administrator can make your project go first on your computer.

### Stop everything

To stop everything that you leave to the platform:

```bash
docker ps --quiet --filter name=queve-nano- | xargs docker stop
```

And to start it again:

```bash
docker ps --all --quiet --filter name=queve-nano- | xargs docker start
```

## Leave

You can leave when you want.

1. Tell the administrator, who removes the node without cutting any answer, and sends you a command that
   deletes what is left. If you do not want to wait, stop the containers first.
2. Run it. If you kept the control, it deletes the container that connected your engine, and you stop
   the engine as you started it. If you left it to the platform, it deletes the agent and the filter.
3. The models that the platform downloaded are still on your disk. To see them and delete them:

    ```bash
    docker volume ls --filter name=queve-nano-
    docker volume rm <the ones that you want to delete>
    ```

    The images of the engines take the most: `docker images` lists them, and `docker rmi` deletes them.

**If the platform no longer exists**, nobody can send you that command, and its engine goes on in your GPU. If you left it to the platform, `docker compose ls` shows two projects of it, such as `queve-nano-agent-lab-1` and
`queve-nano-lab-1`. Stop first the agent, and then the engine. The models stay, and a new node with the same name uses them again. To delete them, look at the step 3:

```bash
docker compose --project-name queve-nano-agent-lab-1 down --volumes
docker compose --project-name queve-nano-lab-1 down
```

## If it does not work

Run [the script](#before-you-start) again: it finds most of these ones.

| What happens | Why |
|---|---|
| `could not select device driver "nvidia"` | The NVIDIA Container Toolkit is missing |
| `permission denied` when talking to Docker | Your user cannot use Docker |
| The administrator does not see it | The command is older than a day, or something in the middle does not allow WebSocket on port 443 |
| Your programs do not have memory in the GPU | A model of the platform is loaded: run them with `./queve-nano-mine` |

For anything else, send the administrator what `docker logs` says of the container that fails.

[toolkit]: https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html

<p align="center"><img src="assets/logo.svg" width="88" alt="Recallary logo"></p>
<h1 align="center">Recallary</h1>
<p align="center"><b>Gives AI agents a long-term memory that forgets on request</b></p>
<p align="center">
  <a href="https://github.com/PRATKIG/recallary/actions/workflows/tests.yml"><img src="https://github.com/PRATKIG/recallary/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
</p>

**Recallary is a free, open-source memory for AI agents.** It stores short notes about a user or project, finds the ones that matter for a question and fits them into a token budget. New facts replace old ones, and forgetting really deletes.

## Quick answers

| Question | Answer |
|---|---|
| **What is Recallary?** | A free command-line tool and library that gives AI agents a long-term memory that forgets on request |
| **Who is it for?** | Developers of assistants and agents that should remember things between conversations |
| **What do I give it?** | Short notes, each with a scope such as a user id |
| **What do I get?** | The best notes for a question, ready to go into a prompt |
| **What does it need?** | Python 3.10 or newer, nothing else |
| **Does it cost anything?** | No. It is open source under the MIT license |

**Jump to:** [Why it exists](#why-it-exists) · [Install](#install) · [Examples](#examples) · [How it works](#how-it-works) · [Limits](#limits) · [FAQ](#faq)

## Why it exists

A language model forgets everything when the conversation ends. Putting the whole history back into the prompt is slow and expensive, and old facts then contradict new ones. If Ann moved from Lyon to Oslo, the agent should know Oslo, and still be able to say where she lived before.

Many systems use a vector database and extra model calls for this. For a few thousand notes per user, good full-text search in SQLite is simple, free and easy to check.

## Install

```bash
pip install git+https://github.com/PRATKIG/recallary
```

It needs Python 3.10 or newer and has no dependencies.

## Examples

The files used here are in the [`examples`](examples) folder.

### Remember, and find what matters

Search ranks by match, age and importance.

```console
$ recallary --scope ann load examples/ann.jsonl
5 new, 1 repeated, 1 replaced
```

```console
$ recallary --scope ann --today 2026-10-10 search 'which city does she live in'
0.83  #5 Ann moved to Porto
      match 1.00, recency 0.41, importance 0.50, last said 2026-09-01
```

### Replace a fact without losing the past

Notes with the same key follow each other. Only the newest is used, and the history stays.

```console
$ recallary --scope ann --today 2026-10-11 add 'Ann lives in Bergen' --key 'home city'
replaced: #7
```

```console
$ recallary --scope ann history 'home city'
2026-03-02 to 2026-09-01  Ann lives in Lyon
2026-09-01 to 2026-10-11  Ann moved to Porto
2026-10-11 to now         Ann lives in Bergen
```

### Build that part of a prompt

The best notes are added until the token budget is full.

```console
$ recallary --scope ann --today 2026-10-12 context 'plan a trip with trains and food for Ann' --tokens 60
- Ann prefers trains to flights (2026-09-14)
- Ann enjoyed the food tour through Lyon (2026-04-10)
- Ann lives in Bergen (2026-10-11)
- Ann wants a quiet hotel near the station (2026-10-05)
- Ann is allergic to peanuts (2026-03-02)
```

### Use it in Python

Scopes keep users apart. A search never looks outside its scope.

```python
from recallary import Memory

store = Memory(":memory:")
store.add("ben", "Ben drinks oat milk", key="milk")
store.add("ben", "Ben switched to soy milk", key="milk")
store.add("zoe", "Zoe drinks no milk")
print([hit.note.text for hit in store.search("ben", "which milk?")])
print(store.forget("ben", everything=True), "notes deleted")
```

Prints:

```text
['Ben switched to soy milk']
2 notes deleted
```

## How it works

- Notes are indexed with SQLite FTS5, which ranks matches with BM25.
- The score combines match, recency and importance. Recency halves every 30 days, which you can change.
- Adding a note with a known key closes the old one and keeps it as history.
- Repeating a note does not store it twice. It counts as seen again.
- `forget` deletes the notes and their entries in the search index.

## Limits

- It searches words, not meaning. "Car" does not find "vehicle", so write notes in plain words.
- It stores what you give it. Deciding what is worth remembering is up to your agent.
- Backups you made earlier still contain notes you forget later.

## FAQ

### What is agent memory?

Facts an AI agent keeps after a conversation ends, so it does not have to ask again.

### Why not put everything into the prompt?

Every token costs time and money, and old facts confuse the model. A few good notes work better than a long history.

### Does it need a vector database?

No. It uses the full-text search that is built into SQLite.

### How are old facts handled?

Give a fact a key, such as `home city`. A new note with that key replaces the old one, and the history keeps both.

### Can I delete everything about a user?

Yes. `forget` with everything set removes all notes of one scope for good.

### Can one user see the notes of another?

Not through a search: every call names one scope, and only that scope is read.

## Related work

[Mem0](https://github.com/mem0ai/mem0) (Apache 2.0) uses models to extract facts and vectors to find them. Recallary does the storage part with plain SQLite.

## More free tools

- [Stepvault](https://github.com/PRATKIG/stepvault) lets AI workflows survive a crash without repeating work
- [Loopwright](https://github.com/PRATKIG/loopwright) runs an AI agent loop that knows when to stop
- [Corpuskiln](https://github.com/PRATKIG/corpuskiln) turns raw chats into a clean fine-tuning dataset

Found a bug or missing something? [Open an issue](https://github.com/PRATKIG/recallary/issues).

## About the author

Hi, I'm Prateek. I founded [SettleBuddy](https://settlebuddy.io), one AI app for your whole move to a new country. It covers visas, housing, learning the language and settling in.

Made by **Prateek Singh** ([Instagram](https://www.instagram.com/yours_trulyprateek/)), founder of **SettleBuddy** ([settlebuddy.io](https://settlebuddy.io))

# Design notes

## Why

Papers at home end up in drawers, phone galleries and chat threads. When someone
needs a passport scan or last year's insurance letter, nobody knows where it is.
DOCO is one place for all of it, run on the home server, usable by everyone in
the family from whatever phone they have.

## Goals

- Scan with a phone camera, with page edges found automatically.
- Read the text on the server, so every document is searchable.
- File things by itself: type, date, sender, expiry. No folder chores.
- Open within the family, browsed one person at a time. Anyone can close a
  document or a folder of their own.
- Keep copies on three separate disks and on Google Drive.
- The backups must make sense without DOCO: ordinary folders, ordinary PDFs.

## Not goals

- Public sign-up or multi-tenant hosting.
- Replacing an accounting or records system.

## Choices

**One container, SQLite.** A household produces thousands of documents, not
millions. SQLite with full text search is enough, and there is no database
server to babysit. A paperless-ngx style stack (Postgres, Redis, workers) was
considered and dropped as too much to keep alive for one home.

**Sorting works offline.** A rule based classifier does the first pass. An AI
model can refine it, but DOCO is fully usable with none configured.

**AI gets text, not images.** Text recognition stays local. Only the recognised
text is sent to a model, and each person can switch that off.

**Copies never delete.** Removing a document moves its copies into a `Removed`
folder. Nothing disappears from a backup because of a tap on a phone.

**Plain files over an archive format.** Backup tools like restic are compact and
encrypted, but you need the tool and the password to read anything back. For
family papers, being able to open the folder in twenty years matters more.

## Look and feel

Quiet and typographic. System fonts for reading, a dot matrix face for the
wordmark and big numbers, black, warm white and a single red. Lists and
hairlines rather than cards everywhere. Works one-handed on a phone.

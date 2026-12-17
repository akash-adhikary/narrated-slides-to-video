# Picture packs

A pack is a folder of pictures that a team shares, such as customer logos. The Studio adds it to the media library by itself when it starts, so everyone
has the same pictures and the assistant knows them.

## Where packs are found

1. `packs/` in this repository (for pictures that may be public).
2. `packs/` in a folder called `narrated-slides-projects` beside this one: clone your team's **private** repository there.
3. Any folder named in the `HTML2MP4_PACKS` environment variable.

Run `git pull` in that repository and restart the Studio to get new pictures. Each version of a pack is added once: a picture you delete doesn't come back,
and a picture of your own with the same name is left alone.

## Making one

```
packs/customer-logos/
  pack.json
  huel.png
  huel-white.png
```

```json
{"format": "html2mp4.pack", "schema": 1, "id": "customer-logos", "version": 1, "name": "Customer logos", "kind": "logo",
 "items": [{"file": "huel-white.png", "name": "Huel logo (white)", "description": "Logo of Huel, in white.", "company": "Huel", "on": "dark"}]}
```

`on` says which background a picture is for. Raise `version` when you add pictures. This repository is public: logos of other companies, photos of colleagues
and anything else that isn't yours to publish belong in a private one.

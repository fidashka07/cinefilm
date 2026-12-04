CI workflow is configured with GitHub Actions.

## Film comments and reactions

The movie details dialog now includes a film-club discussion area. Signed-in users can
comment on a film, reply to top-level comments, like comments, and like films. Likes
trigger a small animated popcorn celebration. Guests can read discussions and are
prompted to log in before participating.

After updating an existing database, apply the included migration:

```bash
flask db upgrade
```

If this is a fresh database, the normal migration setup applies as usual.

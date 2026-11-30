
## F4 / F5 / ALT + Drag — 2026-11-30 10:53:23
- MainWindow F4: ApplicationShortcut -> canvas.zoom_to_piece(selected_piece).
- MainWindow F5: ApplicationShortcut -> canvas.zoom_to_piece(None).
- ALT state captured directly in PieceGraphicsItem.mouseReleaseEvent.
- Dedicated piece_alt_snap_requested signal routes release snapping to the isolated Piece Tool controller.
- Corrected tuple-based piece.position coordinate reads and point-to-point delta arithmetic.
- Green target rings use each other piece's (x, y) origin plus local point coordinates.
- AST validation: PASS (3 modified Python files).
- Existing integration test: NOT RUN - existing test file not found.
- Manual interactive GUI verification: PENDING.

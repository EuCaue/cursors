# SPDX-License-Identifier: GPL-3.0-or-later


def N_(text: str) -> str:
    return text


SECTIONS: list[tuple[str, list[str]]] = [
    (
        N_("General"),
        ["default", "context-menu", "help", "pointer", "progress", "wait",
         "cell", "crosshair", "text", "vertical-text"],
    ),
    (
        N_("Drag and Drop"),
        ["alias", "copy", "move", "no-drop", "not-allowed", "grab", "grabbing", "all-scroll"],
    ),
    (
        N_("Resize"),
        ["col-resize", "row-resize", "n-resize", "e-resize", "s-resize", "w-resize",
         "ne-resize", "nw-resize", "se-resize", "sw-resize",
         "ew-resize", "ns-resize", "nesw-resize", "nwse-resize"],
    ),
    (N_("Zoom"), ["zoom-in", "zoom-out"]),
]

OTHERS_TITLE = N_("Other")

# Only legacy X names that mean the same cursor; approximations would show the wrong image.
ALIASES: dict[str, list[str]] = {
    "default": ["left_ptr", "arrow", "top_left_arrow"],
    "help": ["question_arrow", "whats_this", "left_ptr_help"],
    "pointer": ["hand2", "hand", "pointing_hand"],
    "progress": ["left_ptr_watch", "half-busy"],
    "wait": ["watch"],
    "cell": ["plus"],
    "crosshair": ["cross", "tcross"],
    "text": ["xterm", "ibeam"],
    "alias": ["link", "dnd-link"],
    "copy": ["dnd-copy"],
    "move": ["dnd-move"],
    "no-drop": ["dnd-no-drop"],
    "not-allowed": ["crossed_circle", "forbidden"],
    "grab": ["openhand"],
    "grabbing": ["closedhand"],
    "all-scroll": ["fleur", "size_all"],
    "col-resize": ["split_h"],
    "row-resize": ["split_v"],
    "ew-resize": ["sb_h_double_arrow", "h_double_arrow", "size_hor"],
    "ns-resize": ["sb_v_double_arrow", "v_double_arrow", "size_ver"],
    "nesw-resize": ["fd_double_arrow", "size_bdiag"],
    "nwse-resize": ["bd_double_arrow", "size_fdiag"],
    "n-resize": ["top_side"],
    "e-resize": ["right_side"],
    "s-resize": ["bottom_side"],
    "w-resize": ["left_side"],
    "ne-resize": ["top_right_corner"],
    "nw-resize": ["top_left_corner"],
    "se-resize": ["bottom_right_corner"],
    "sw-resize": ["bottom_left_corner"],
    "zoom-in": ["zoom_in"],
    "zoom-out": ["zoom_out"],
}

LABELS: dict[str, str] = {
    "default": N_("Arrow"),
    "context-menu": N_("Context Menu"),
    "help": N_("Help"),
    "pointer": N_("Link"),
    "progress": N_("Working in Background"),
    "wait": N_("Busy"),
    "cell": N_("Cell"),
    "crosshair": N_("Precision"),
    "text": N_("Text"),
    "vertical-text": N_("Vertical Text"),
    "alias": N_("Make Shortcut"),
    "copy": N_("Copy"),
    "move": N_("Move"),
    "no-drop": N_("Can't Drop Here"),
    "not-allowed": N_("Not Allowed"),
    "grab": N_("Grab"),
    "grabbing": N_("Grabbing"),
    "all-scroll": N_("Scroll Any Direction"),
    "col-resize": N_("Resize Column"),
    "row-resize": N_("Resize Row"),
    "n-resize": N_("Resize Top"),
    "e-resize": N_("Resize Right"),
    "s-resize": N_("Resize Bottom"),
    "w-resize": N_("Resize Left"),
    "ne-resize": N_("Resize Top Right"),
    "nw-resize": N_("Resize Top Left"),
    "se-resize": N_("Resize Bottom Right"),
    "sw-resize": N_("Resize Bottom Left"),
    "ew-resize": N_("Resize Horizontally"),
    "ns-resize": N_("Resize Vertically"),
    "nesw-resize": N_("Resize Diagonally ↗"),
    "nwse-resize": N_("Resize Diagonally ↖"),
    "zoom-in": N_("Zoom In"),
    "zoom-out": N_("Zoom Out"),
}

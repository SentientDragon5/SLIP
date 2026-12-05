"""
SLIP UI Field Editors Package: Standardized property field editors.
"""

from slip.ui.field_editors.slider import Slider, FloatSliderSpinBox, _FloatCallable
from slip.ui.field_editors.color_picker import (
    Color, ColorPickerDialog, ColorWheelWidget,
    ValueBarWidget, rgb_to_hsv, hsv_to_rgb, rgb_to_hsl, hsl_to_rgb
)
from slip.ui.field_editors.color_box import ColorPickerBox, ColorBox, ColorButton
from slip.ui.field_editors.spinbox import (
    ScrubMixin, DraggableDoubleSpinBox, DraggableSpinBox, DoubleSpinBox, SpinBox
)
from slip.ui.field_editors.vector_edit import LinkedValuesEdit, Vector2Edit
from slip.ui.field_editors.text_field import TextField, LineEdit
from slip.ui.field_editors.choice_box import ChoiceBox
from slip.ui.field_editors.font_box import FontBox
from slip.ui.field_editors.reference import REFERENCE_PREFIX, ReferenceField, set_editor_value

__all__ = [
    # Slider
    "Slider",
    "FloatSliderSpinBox",
    "_FloatCallable",
    # Color
    "Color",
    "ColorPickerDialog",
    "ColorWheelWidget",
    "ValueBarWidget",
    "ColorPickerBox",
    "ColorBox",
    "ColorButton",
    "rgb_to_hsv",
    "hsv_to_rgb",
    "rgb_to_hsl",
    "hsl_to_rgb",
    # Spinbox
    "ScrubMixin",
    "DraggableDoubleSpinBox",
    "DraggableSpinBox",
    "DoubleSpinBox",
    "SpinBox",
    # Vector
    "Vector2Edit",
    "LinkedValuesEdit",
    # Text
    "TextField",
    "LineEdit",
    # Choice
    "ChoiceBox",
    "FontBox",
    # Variable references
    "REFERENCE_PREFIX",
    "ReferenceField",
    "set_editor_value",
]

from preprocessors.import_grass import Import2GrassPreprocessor
from preprocessors.reclassify import ReclassifyPreprocessor
from preprocessors.select_bands import SelectBandsPreprocessor
from preprocessors.set_null import SetNullPreprocessor
from preprocessors.threshold import ThresholdPreprocessor
from MOLCAP.preprocessors.tile_to_region import TileClipOrMergePreprocessor

available_preprocessors = {
    "import_grass": Import2GrassPreprocessor,
    "reclassify": ReclassifyPreprocessor,
    "select_bands": SelectBandsPreprocessor,
    "set_null": SetNullPreprocessor,
    "threshold": ThresholdPreprocessor,
    "tile_clip_merge": TileClipOrMergePreprocessor
}

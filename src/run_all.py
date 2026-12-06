import analyse_data
import clean_data
import mine_data
from common import go_to_script_folder

go_to_script_folder()
for number, step in enumerate((clean_data, analyse_data, mine_data), start=1):
    print(f"\n{'#' * 70}\n# STEP {number}/3: {step.__name__}\n{'#' * 70}")
    step.main()
print("\nAll done. Look in research/clean/, analysis_output/ and models/")

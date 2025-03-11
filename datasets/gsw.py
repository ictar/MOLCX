from grass.script import run_command, parse_command


class GSW_v1_2:
    @classmethod
    def null_setter(cls, inp):
        """Written based on Phase1\CINECA_processing_and_data\Static_products_processing\Africa_v2\Import_missing_WSF.py

        Args:
            inp (str): Name of raster map for which to edit null values
        """        
        run_command("g.region", raster=inp)
        #set 0 to null
        run_command("r.null", map=inp, setnull=0)
        #set null to 1
        run_command("r.null", map=inp, null=1)
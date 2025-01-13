
# Installation

## In CINECA
### 1. Setup python environment
1. List all available python in CINECA: `module avail python`
2. Load python environment: `module load python/3.11.7--gcc--10.2.0`
3. Create a virtual enviroment: `python3.11 -m venv legend_matcher`
4. Activate the enviroment: `source legend_matcher/bin/activate`

### 2. Install GRASS
1. Loading spack: `module load spack/0.21.0-83a`
2. Install grass from github: `spack install grass@8.2.0`
3. Load grass: `spack load grass@8.2.0`
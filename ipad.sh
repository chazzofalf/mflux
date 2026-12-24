#!/bin/bash
if [[ -z "$2" ]] ; then
	echo "You need an input image file and an output filepath prefix" 
	exit 1
fi
if [[ -z "$3" ]] ; then
	z3=13
else
	z3=$3
fi
./expand_script_general_conda.sh --width 1472 --height 1104 --image-paths "$1" --output "$2"  --num_images "$z3"

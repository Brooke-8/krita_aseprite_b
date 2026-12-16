# Krita Aseprite file plugin

Krita plugin for working with Aseprite files (`*.aseprite` / `*.ase`)

![Demo image](demo.png)

## Installation

To install this plugin, simply copy (or make a symbolic link of) both the `krita_aseprite.desktop` file and `krita_aseprite/` folder to the `pykrita/` folder in your resource folder (`Settings -> Manage Resources -> Open Resource Folder`)

Then simply enable the plugin in the Python Plugin Manager (`Settings -> Configure Krita -> Python Plugin Manager`)

## Usage

Open aseprite file: `Tools -> Scripts -> Open Aseprite file...`

## What works

This is a fork of iskake's plugin, the main change is that you can save to aseprite files because I wanted to do that :)
Everything that worked in that plugin as of december 2026 works in this one:
>So far the project is in a state where most "normal" single frame images load correctly. Specifically there is support for opening Aseprite files into a new document with all cels from the first frame.

and also you can save as aseprite files! Saving takes the current krita layer tree and exports as an equivelent aseprite tree. Filter layers and masks are applied on groups/subgroups paint layers below them. Vector layers are rasterized. Filter opacity is ignored. 




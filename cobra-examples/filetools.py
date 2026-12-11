"""filetools - look at and manage files and folders (a CrimCobra module).

Use it with:   use filetools
    set names to list_files with "exercises"      a list; folders end with /
    if folder_exists with "exercises" is 1, then do: ...
    set size to file_size with "notes.txt"        bytes
    copy_file with "a.txt" and "b.txt"
    move_file with "a.txt" and "old/a.txt"
    delete_folder with "old"                      deletes the folder and everything in it
    set kind to file_extension with "photo.PNG"   .png

Everything stays inside your program's folder (or the save folder), the same safety rule as Crim+'s own file statements.
"""
import os
import shutil

import crimcobra


def list_files(folder="."):
    path = crimcobra.path(folder)
    if not os.path.isdir(path):
        crimcobra.error(f"'{folder}' isn't a folder.")
    return [name + ("/" if os.path.isdir(os.path.join(path, name)) else "") for name in sorted(os.listdir(path))]


def folder_exists(folder):
    return os.path.isdir(crimcobra.path(folder))


def file_size(name):
    path = crimcobra.path(name)
    if not os.path.isfile(path):
        crimcobra.error(f"I can't find the file '{name}'.")
    return os.path.getsize(path)


def copy_file(source, target):
    from_path = crimcobra.path(source)
    if not os.path.isfile(from_path):
        crimcobra.error(f"I can't find the file '{source}'.")
    to_path = crimcobra.path(target, write=True)
    os.makedirs(os.path.dirname(to_path) or ".", exist_ok=True)
    shutil.copyfile(from_path, to_path)


def move_file(source, target):
    from_path = crimcobra.path(source)
    if not os.path.isfile(from_path):
        crimcobra.error(f"I can't find the file '{source}'.")
    to_path = crimcobra.path(target, write=True)
    os.makedirs(os.path.dirname(to_path) or ".", exist_ok=True)
    shutil.move(from_path, to_path)


def delete_folder(folder):
    path = os.path.realpath(crimcobra.path(folder, write=True))
    if path in (os.path.realpath(crimcobra.program_folder()), os.path.realpath(crimcobra.save_folder())):
        crimcobra.error("I won't delete the program's own folder.")
    if not os.path.isdir(path):
        crimcobra.error(f"'{folder}' isn't a folder.")
    shutil.rmtree(path)


def file_extension(name):
    return os.path.splitext(str(name))[1].lower()

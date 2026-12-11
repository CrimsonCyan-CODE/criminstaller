"""Tells PyInstaller which parts of Python's standard library to put inside crim.exe.

crim (crim.exe on Windows) only contains the Python modules it can SEE being used. A rose module with Python in it (CrimCobra) is loaded
while a program runs, so PyInstaller can't see what it will import. Listing the commonly useful modules here makes them
available to those modules. (Packages that are not part of Python, like requests, are not included: put those in
%USERPROFILE%\\.rose\\site-packages with  python -m pip install --target "%USERPROFILE%\\.rose\\site-packages" requests)

This file is never run. build_installer.bat / build_installer.sh add it with  --hidden-import cobra_stdlib.
Add a line here if one of your modules needs a standard module that is missing.
"""


def _bundle_these():
    import argparse, array, base64, bisect, bz2, calendar, cmath, codecs, collections, colorsys, configparser, contextlib  # noqa
    import copy, csv, ctypes, dataclasses, datetime, decimal, difflib, email, email.mime.text, enum, fnmatch, fractions  # noqa
    import functools, getpass, glob, graphlib, gzip, hashlib, heapq, hmac, html, html.parser, http.client, http.cookies  # noqa
    import http.server, imaplib, io, ipaddress, itertools, json, locale, logging, lzma, math, mimetypes, numbers  # noqa
    import operator, os, pathlib, pickle, platform, pprint, queue, random, re, secrets, select, shlex, shutil, signal  # noqa
    import smtplib, socket, socketserver, sqlite3, ssl, statistics, string, struct, subprocess, sys, tarfile, tempfile  # noqa
    import textwrap, threading, time, timeit, tkinter, tkinter.filedialog, tkinter.messagebox, tkinter.simpledialog  # noqa
    import tomllib, traceback, typing, unicodedata, urllib.error, urllib.parse, urllib.request, uuid, webbrowser  # noqa
    import xml.dom.minidom, xml.etree.ElementTree, zipfile, zlib, zoneinfo  # noqa
    if os.name == "nt":
        import msvcrt, winreg, winsound  # noqa  (Windows only)

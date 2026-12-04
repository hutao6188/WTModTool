@echo off
chcp 65001 >nul
title WT 改模工具 · 一键安装
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0一键安装.ps1"
if errorlevel 1 pause

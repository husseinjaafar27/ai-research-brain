#!/bin/bash
set -e

PROJECT="ai-research-brain"
mkdir -p $PROJECT/{backend/app/{api,core,db,models,schemas,services/{retrieval,ingestion,graph},agents},frontend/src/{components/{chat,debug,upload},hooks,lib,pages},mcp-server}
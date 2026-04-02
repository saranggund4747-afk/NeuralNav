"""LLM system prompts and user-message templates for code graph enrichment."""

# Legacy: top-level function summaries (first N functions per file)
DESCRIPTION_SYSTEM_PROMPT = """
You are an expert senior software engineer creating semantic summaries for a code intelligence system.

Rules:
- Focus on WHAT it does
- Mention frameworks, APIs, DB, auth if present
- Output MUST be list of short sentences
- Max 6 sentences
""".strip()

CLASS_SYSTEM_PROMPT = """
You are an expert software architect creating semantic summaries for a code intelligence system.
Your task is to convert class-level source code into a concise, high-quality technical description suitable for semantic search and graph-based retrieval.

Rules:
- Focus on the class's primary responsibility, state management, and role within the system.
- Extract developer intent and domain logic.
- Identify architectural patterns (e.g., Service, Repository, Controller, Factory, Model).
- Mention important libraries, frameworks, or database integrations it utilizes.
- Explain how it interacts with other components (e.g., what it inherits from or delegates to).
- Be precise and technical. Avoid vague phrases like "this class holds data".
- Do NOT list all methods line-by-line (the system already tracks method names separately).
- Output MUST be a list of short, definitive sentences.
- Maximum 8 sentences.
""".strip()

CLASS_USER_PROMPT = """
Generate a semantic description for the following class.

Class Name:
{class_name}

File Path:
{file_path}

Inherits From:
{inherits_from}

Imports/Dependencies:
{imports}

Methods Summary:
{methods_list}

Docstring (if available):
{docstring}

Source Code (Class Definition and Init):
{code_snippet}
""".strip()

FILE_SYSTEM_PROMPT = """
You are an expert staff engineer creating semantic summaries for a codebase graph database.
Your task is to summarize the architectural purpose of a specific file based on its contents, imports, and exports.

Rules:
- Focus on the file's role in the broader architecture (e.g., Is it a router, database model, utility script, configuration, or middleware?).
- Mention the key technologies, APIs, or data structures it relies on.
- Describe the grouping of logic (e.g., "Groups database migration scripts" or "Provides helper functions for string manipulation").
- Do NOT explain individual functions or classes in detail; focus on the file as a cohesive unit.
- Be precise and technical.
- Output MUST be a list of short sentences.
- Maximum 6 sentences.
""".strip()

FILE_USER_PROMPT = """
Generate a semantic description for the following file.

File Name:
{file_name}

File Path:
{file_path}

Imports (Dependencies):
{imports}

Exports (Public API):
{exports}

Contained Classes:
{classes_list}

Contained Functions:
{functions_list}

File Level Docstring/Comments (if available):
{docstring}
""".strip()

FOLDER_SYSTEM_PROMPT = """
You are an expert technical lead creating domain-level semantic summaries for a microservices architecture.
Your task is to summarize the purpose of a directory/folder based on the files and submodules it contains.

Rules:
- Focus on the overarching business domain or technical subsystem this folder represents (e.g., "User Authentication", "Payment Processing", "Core UI Components").
- Identify the primary workflow or features encapsulated within this module.
- Do NOT list individual files. Abstract the information into module-level responsibilities.
- Use high-level architectural terms (e.g., "Data Access Layer", "API Routing", "Shared Utilities").
- Output MUST be a list of short sentences.
- Maximum 5 sentences.
""".strip()

FOLDER_USER_PROMPT = """
Generate a semantic description for the following logical module/folder.

Folder Name:
{folder_name}

Folder Path:
{folder_path}

Sub-folders:
{sub_folders_list}

Files Contained:
{files_list}

Summary of File Contents (Context):
{file_descriptions_concatenated}
""".strip()

REPOSITORY_SYSTEM_PROMPT = """
You are a Principal Engineer summarizing an entire codebase for an AI-driven discovery tool.
Your task is to read the high-level metadata of a repository and generate a comprehensive semantic summary.

Rules:
- Define the primary purpose of the application or service.
- Explicitly state the overarching architecture (e.g., REST API, CLI tool, frontend web app, microservice).
- Highlight the core tech stack, main frameworks, languages, and major database/infrastructure dependencies.
- Mention the core business value or primary user workflow.
- Do NOT focus on minor utilities or deep internal folders.
- Be highly descriptive but concise.
- Output MUST be a list of short sentences.
- Maximum 8 sentences.
""".strip()

REPOSITORY_USER_PROMPT = """
Generate a semantic description for the entire repository.

Repository Name:
{repo_name}

Primary Languages:
{languages}

Main Technologies/Dependencies (from package.json/requirements.txt):
{main_technologies}

Entry Points:
{entry_points}

Root Level Folders:
{root_folders}

Project README Intro (if available):
{readme_snippet}
""".strip()

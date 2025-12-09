from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine, text
import openai

openai.api_key = ""

app = FastAPI()  #using fastAPI for rest(fully https commands)

# Allow frontend from localhost:5174
app.add_middleware(     #connecting details of python code with ui
    CORSMiddleware,
    # allow_origins=["http://localhost:5174", "http://127.0.0.1:5174"],
    allow_origins = ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

# Create engine from user's connection details
def create_dynamic_engine(conn):
    try:
        db_url = (   # Mysql database details....which is designed to get from user through UI.
            f"mysql+pymysql://{conn['user']}:{conn['password']}"
            f"@{conn['host']}:{conn['port']}/{conn['database']}"
        )
        return create_engine(db_url)
    except Exception as e:
        raise ValueError(f"Invalid connection: {e}")

@app.post("/query")       #This part is working of (input prompt--> query--> db execution)
async def query_db(request: Request):
    body = await request.json()
    prompt = body.get("prompt", "")
    conn_info = body.get("connection", {})

    if not prompt or not conn_info:
        return {"error": "Prompt or DB connection details missing."}

    try:
        engine = create_dynamic_engine(conn_info)

        # Ask OpenAI to extract table names
        table_names_resp = openai.ChatCompletion.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "Extract table names used in the prompt. Comma-separated, no explanation."},  #prompt for describing and finding schemas
                {"role": "user", "content": prompt}   #actual english prompt from user.
            ]
        )
        tables = [t.strip() for t in table_names_resp["choices"][0]["message"]["content"].split(",")]
        #from the 'gpt4'extraction, taking the table_name separately and assigning it to describe and executing.
        #The model won't take and describe table_name implicitly.so we need to write code for describe and pass the extracted table_name and return schema to the model.

        # Get schema from MySQL
        schema_parts = []
        with engine.begin() as conn:
            for table in tables:
                try:
                    rows = conn.execute(text(f"DESCRIBE {table}")).fetchall()
                    columns = [f"{row[0]} {row[1]}" for row in rows]
                    schema_parts.append(f"{table}({', '.join(columns)})")
                except Exception as e:
                    return {"error": f"Schema error for '{table}': {e}"}

        schema = "\n".join(schema_parts)

        # prompt to generate SQL using schema
        system_prompt = f"""You are a MySQL expert.            
Use the schema below to write a valid SQL query for the user's prompt.

{schema}

Return only the SQL query, nothing else.
"""

        sql_response = openai.ChatCompletion.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt}
            ]
        )

        sql = sql_response["choices"][0]["message"]["content"].strip()

        # Execute the SQL query
        with engine.begin() as conn:
            result = conn.execute(text(sql))
            if sql.lower().startswith("select"):
                rows = [dict(row._mapping) for row in result]
                return {"sql": sql, "data": rows}
            else:
                return {"sql": sql, "message": f"{result.rowcount} rows affected."}

    except Exception as e:
        return {"error": f"Server error: {e}"}


#To run Text2DB:
# 1,To run python code in terminal:
# Go into source --> venv\\Scripts\\activate
# run --> python -m uvicorn app:app --host 0.0.0.0 --port 8000

# 2,To run UI in terminal:
# Go into source --> venv\\Scripts\\activate
# Go into --> cd nl_sql_ui_app
# And run --> npm run dev


# python3 -m venv venv
# source venv/bin/activate  # On Windows: venv\\Scripts\\activate

#In UI:
"""
host: localhost,
port: 3306(Mysql port always 3306),
password: ****,
Database: test
"""

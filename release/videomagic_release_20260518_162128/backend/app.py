from videomagic import create_app

app = create_app()

if __name__ == "__main__":
    import uvicorn

    # Use explicit factory import path to avoid accidentally importing another `app` module.
    uvicorn.run("videomagic.application:create_app", factory=True, host="0.0.0.0", port=8000, reload=True)

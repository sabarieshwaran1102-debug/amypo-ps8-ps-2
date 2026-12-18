from packages.common.rag_modules import DocumentLoader

def main():
    loader = DocumentLoader(knowledge_base_dir="data/knowledge_base")
    documents = loader.load_directory()

    print("\n========== AMYPO DOCUMENT LOADER TEST ==========")
    print("Total documents loaded:", len(documents))

    for index, document in enumerate(documents, start=1):
        print(f"\nDocument {index}")
        print("Document ID:", document.id)
        print("Metadata:", document.metadata)
        print("Content preview:")
        print(document.text[:300])

    print("\n========== TEST COMPLETED ==========")

if __name__ == "__main__":
    main()

const storeName = 'voices'

function openDatabase() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open('voiceforge-saved-voices', 1)
    request.onupgradeneeded = () => {
      const store = request.result.createObjectStore(storeName, { keyPath: 'id', autoIncrement: true })
      store.createIndex('name', 'name', { unique: true })
    }
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
}

async function runTransaction(mode, operation) {
  const database = await openDatabase()
  try {
    return await new Promise((resolve, reject) => {
      const transaction = database.transaction(storeName, mode)
      const request = operation(transaction.objectStore(storeName))
      transaction.oncomplete = () => resolve(request.result)
      transaction.onabort = () => reject(transaction.error ?? request.error)
    })
  } finally {
    database.close()
  }
}

export function loadSavedVoices() {
  return runTransaction('readonly', store => store.getAll())
}

export async function saveVoice(name, reference) {
  const id = await runTransaction('readwrite', store => store.add({ name, reference }))
  return { id, name, reference }
}

export function removeSavedVoice(id) {
  return runTransaction('readwrite', store => store.delete(id))
}

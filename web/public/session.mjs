// Authentication must not depend on GitHub history being available.
export async function restoreSession({
  readSession,
  loadReviews,
  onAuthenticated,
  onUnauthenticated,
  onError,
}) {
  let data;
  try {
    data = await readSession();
  } catch (error) {
    onUnauthenticated(error);
    return false;
  }
  onAuthenticated(data);
  try {
    await loadReviews();
  } catch (error) {
    if (error.status === 401) {
      onUnauthenticated(error);
      return false;
    }
    onError(error);
  }
  return true;
}

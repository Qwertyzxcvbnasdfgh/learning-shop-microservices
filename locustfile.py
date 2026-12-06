from locust import HttpUser, between, task


class Shopper(HttpUser):
    wait_time = between(0.1, 0.5)

    @task(4)
    def catalog(self):
        self.client.get('/products', name='/products')

    @task(1)
    def health(self):
        self.client.get('/health')

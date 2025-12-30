import axios from 'axios'

export function ping() {
  return axios.get('http://0.0.0.0:8080/api/ping/')
}

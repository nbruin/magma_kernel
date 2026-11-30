from ipykernel.kernelapp import IPKernelApp

from .kernel import MagmaKernel

if __name__ == "__main__":
    IPKernelApp.launch_instance(kernel_class=MagmaKernel)
